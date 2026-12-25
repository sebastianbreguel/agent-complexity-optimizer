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
