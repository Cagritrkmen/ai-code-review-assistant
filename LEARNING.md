# Learning roadmap (Turkish teaching)
For each milestone: explain concept from zero, relate to frontend experience, show a tiny example, implement, test, ask questions, wait for answers.
1. FastAPI, REST, Pydantic, request/response lifecycle, Dockerfile/image/container/Compose.
2. LLM inference, tokens, context window, system/user messages, prompt engineering, temperature, structured output vs JSON parsing, provider adapters, retries and timeouts. Explain why RAG is not required here.
3. Code review vs static analysis, severity vs confidence, hallucination, line grounding, prompt injection, secret handling.
4. Evaluation dataset, TP/FP/FN, precision/recall/F1, false positives, latency, cost, reproducibility. Define finding matching by category and line overlap before scoring; manually adjudicate ambiguous findings.
5. Streaming vs validated final JSON (do not stream partial findings as trusted), deployment basics, observability and README.
Interview questions: Why use an LLM rather than only a linter? How do you validate structured output? How do you prevent prompt injection in code comments? How do you measure review accuracy? Why is model confidence not a probability? Why no vector DB? How do you protect API keys? How do you handle long files and context limits? How does Docker Compose help? Ask one question at a time during mock interview and correct misconceptions.
