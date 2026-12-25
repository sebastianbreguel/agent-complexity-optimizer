export function fib(n: number): number {
  return n < 2 ? n : fib(n - 1) + fib(n - 2); // expect: exponential-recursion
}

export function fibRemembered(n: number, memo: Map<number, number>): number {
  const known = memo.get(n);

  const value = known ?? fibRemembered(n - 1, memo) + fibRemembered(n - 2, memo);
  memo.set(n, value);
  return value;
}

export function depth(node: Node): number {
  return depth(node.left) + depth(node.right);
}

export function countdown(n: number): number {
  return n % 2 ? countdown(n - 1) : countdown(n - 2);
}

// TODO: memoize this, it is slow without a cache
export function ways(n: number): number {
  // no cache yet
  return n < 2 ? 1 : ways(n - 1) + ways(n - 2); // expect: exponential-recursion
}

export function words(size: number, text: string): string[] {
  return size === 0 ? [text] : words(size - 1, text + 'a').concat(words(size - 1, text + 'b'));
}

export function best(day: number, holding: boolean): number {
  return day === 0 ? 0 : Math.max(best(day - 1, true), best(day - 1, false)); // expect: exponential-recursion
}
