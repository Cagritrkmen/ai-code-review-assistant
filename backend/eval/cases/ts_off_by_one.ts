export function lastItems<T>(items: T[], count: number): T[] {
  const result: T[] = [];
  for (let i = items.length - count; i <= items.length; i++) {
    result.push(items[i]);
  }
  return result;
}
