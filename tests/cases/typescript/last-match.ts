export function lastAnswer(messages: Message[]) {
  return messages.filter((message) => message.isAnswer).at(-1); // expect: full-scan-for-first
}

export function newestOpen(orders: Order[]) {
  return orders.filter((order) => order.open).pop(); // expect: full-scan-for-first
}

export function paused(messages: Message[]) {
  return messages
    .filter((message) => message.paused)
    .at(-1); // expect: full-scan-for-first
}

export function fileName(path: string) {
  return path.split("/").filter(Boolean).at(-1) ?? path; // the parts of one path
}

export function secondToLast(orders: Order[]) {
  return orders.filter((order) => order.open).at(-2);
}
