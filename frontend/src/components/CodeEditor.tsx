"use client";

import { javascript } from "@codemirror/lang-javascript";
import { python } from "@codemirror/lang-python";
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import {
  Compartment,
  EditorState,
  Prec,
  RangeSetBuilder,
  StateEffect,
  StateField,
} from "@codemirror/state";
import { Decoration, type DecorationSet, EditorView, keymap } from "@codemirror/view";
import { tags } from "@lezer/highlight";
import { basicSetup } from "codemirror";
import { type Ref, useEffect, useImperativeHandle, useRef } from "react";

import { SEVERITY_RANK } from "@/lib/severity";
import type { Language, Severity } from "@/lib/types";

export interface EditorHighlight {
  startLine: number;
  endLine: number;
  severity: Severity;
  selected: boolean;
}

export interface CodeEditorHandle {
  /** Scroll a 1-based line into the middle of the viewport. */
  revealLine(line: number): void;
}

interface CodeEditorProps {
  value: string;
  language: Language;
  highlights: readonly EditorHighlight[];
  onChange(value: string): void;
  /** Ctrl/Cmd+Enter inside the editor. */
  onSubmit(): void;
  ref?: Ref<CodeEditorHandle>;
}

// ------------------------------------------------------------ highlights
// CodeMirror state is immutable and changes via transactions (similar to a
// Redux reducer). A StateEffect carries new highlights; a StateField keeps
// the decorations and maps them through edits so they follow the text.

const setHighlights = StateEffect.define<readonly EditorHighlight[]>();

function buildDecorations(
  state: EditorState,
  highlights: readonly EditorHighlight[],
): DecorationSet {
  // Several findings can share a line: keep the worst severity per line.
  const byLine = new Map<number, { severity: Severity; selected: boolean }>();
  for (const h of highlights) {
    const last = Math.min(h.endLine, state.doc.lines);
    for (let line = Math.max(1, h.startLine); line <= last; line += 1) {
      const current = byLine.get(line);
      byLine.set(line, {
        severity:
          current && SEVERITY_RANK[current.severity] > SEVERITY_RANK[h.severity]
            ? current.severity
            : h.severity,
        selected: (current?.selected ?? false) || h.selected,
      });
    }
  }
  const builder = new RangeSetBuilder<Decoration>();
  for (const line of [...byLine.keys()].sort((a, b) => a - b)) {
    const { severity, selected } = byLine.get(line)!;
    const className = `cm-finding cm-finding-${severity}${selected ? " cm-finding-selected" : ""}`;
    builder.add(state.doc.line(line).from, state.doc.line(line).from, Decoration.line({ class: className }));
  }
  return builder.finish();
}

const highlightField = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(decorations, transaction) {
    let next = decorations.map(transaction.changes);
    for (const effect of transaction.effects) {
      if (effect.is(setHighlights)) next = buildDecorations(transaction.state, effect.value);
    }
    return next;
  },
  provide: (field) => EditorView.decorations.from(field),
});

// ------------------------------------------------------------ theme

// Colours only; layout metrics (font size, line height, font family) live in
// globals.css next to the rest of the page styles.
const editorTheme = EditorView.theme(
  {
    "&": { backgroundColor: "var(--color-panel)" },
    ".cm-content": { caretColor: "var(--color-accent)", padding: "12px 0" },
    ".cm-gutters": {
      backgroundColor: "var(--color-panel)",
      color: "#6f7885",
      border: "none",
      borderRight: "1px solid var(--color-line)",
    },
    ".cm-activeLineGutter": { backgroundColor: "transparent", color: "var(--color-ink)" },
    ".cm-activeLine": { backgroundColor: "rgba(255,255,255,0.025)" },
    "&.cm-focused .cm-selectionBackground, .cm-selectionBackground": {
      backgroundColor: "rgba(79,209,165,0.18) !important",
    },
    ".cm-cursor": { borderLeftColor: "var(--color-accent)" },
    "&.cm-focused": { outline: "none" },
  },
  { dark: true },
);

const syntaxColors = HighlightStyle.define([
  { tag: [tags.keyword, tags.controlKeyword, tags.modifier], color: "#c4a7ff" },
  { tag: [tags.string, tags.special(tags.string)], color: "#9be29b" },
  { tag: [tags.number, tags.bool, tags.null], color: "#ffb86b" },
  { tag: [tags.comment], color: "#7d8693", fontStyle: "italic" },
  { tag: [tags.function(tags.variableName), tags.function(tags.propertyName)], color: "#7cc4ff" },
  { tag: [tags.definition(tags.variableName), tags.className, tags.typeName], color: "#ffd479" },
  { tag: [tags.operator, tags.punctuation], color: "#b4bcc6" },
  { tag: [tags.propertyName], color: "#9fd7ff" },
]);

function languageExtension(language: Language) {
  return language === "python" ? python() : javascript({ typescript: language === "typescript" });
}

// ------------------------------------------------------------ component

export function CodeEditor({
  value,
  language,
  highlights,
  onChange,
  onSubmit,
  ref,
}: CodeEditorProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<EditorView | null>(null);
  const languageSlot = useRef(new Compartment());
  const remeasureSlot = useRef(new Compartment());
  // Refs keep the latest callbacks without recreating the editor.
  const onChangeRef = useRef(onChange);
  const onSubmitRef = useRef(onSubmit);
  useEffect(() => {
    onChangeRef.current = onChange;
    onSubmitRef.current = onSubmit;
  });

  // Create the editor once (imperative library inside React).
  useEffect(() => {
    if (!hostRef.current) return;
    const view = new EditorView({
      parent: hostRef.current,
      state: EditorState.create({
        doc: value,
        extensions: [
          Prec.highest(
            keymap.of([{ key: "Mod-Enter", run: () => (onSubmitRef.current(), true) }]),
          ),
          basicSetup,
          languageSlot.current.of(languageExtension(language)),
          editorTheme,
          syntaxHighlighting(syntaxColors),
          highlightField,
          remeasureSlot.current.of([]),
          EditorView.contentAttributes.of({
            "aria-label": "Source code editor. Press Control or Command plus Enter to review.",
          }),
          EditorView.updateListener.of((update) => {
            if (update.docChanged) onChangeRef.current(update.state.doc.toString());
          }),
        ],
      }),
    });
    viewRef.current = view;

    // CodeMirror measures line heights once and then only re-measures after
    // its own DOM changes. On a cold page load the final styles can apply a
    // moment after that first measurement (observed in Edge: lines go from
    // 24px to 20.8px with no editor DOM change), leaving the line-number
    // gutter out of line with the text. When the content resizes and the
    // real line height disagrees with CodeMirror's, swap a theme in a
    // compartment: a public API path that makes CodeMirror re-measure.
    const remeasureIfStale = () => {
      const line = view.contentDOM.querySelector(".cm-line");
      if (!line) return;
      const actual = line.getBoundingClientRect().height;
      if (Math.abs(actual - view.defaultLineHeight) > 0.5) {
        view.dispatch({ effects: remeasureSlot.current.reconfigure(EditorView.theme({})) });
      }
    };
    const resizeObserver =
      typeof ResizeObserver === "undefined" ? null : new ResizeObserver(remeasureIfStale);
    resizeObserver?.observe(view.contentDOM);

    return () => {
      resizeObserver?.disconnect();
      view.destroy();
      viewRef.current = null;
    };
    // Initial value/language only; later changes are synced below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // External value changes (e.g. "load sample") -> replace the document.
  useEffect(() => {
    const view = viewRef.current;
    if (view && view.state.doc.toString() !== value) {
      view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: value } });
    }
  }, [value]);

  useEffect(() => {
    viewRef.current?.dispatch({
      effects: languageSlot.current.reconfigure(languageExtension(language)),
    });
  }, [language]);

  useEffect(() => {
    viewRef.current?.dispatch({ effects: setHighlights.of(highlights) });
  }, [highlights]);

  useImperativeHandle(ref, () => ({
    revealLine(line: number) {
      const view = viewRef.current;
      if (!view) return;
      const safeLine = Math.min(Math.max(1, line), view.state.doc.lines);
      view.dispatch({
        effects: EditorView.scrollIntoView(view.state.doc.line(safeLine).from, { y: "center" }),
      });
    },
  }));

  return <div ref={hostRef} className="h-full min-h-0 overflow-hidden" data-testid="code-editor" />;
}
