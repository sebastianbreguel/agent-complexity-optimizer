// Count the paid orders of every user.
const N = 4000;

function makeInput(n) {
  const users = Array.from({ length: n }, (_, index) => ({ id: index }));
  const orders = Array.from({ length: n }, (_, index) => ({ userId: (index * 7) % n, paid: index % 3 === 0 }));
  return [users, orders];
}

function before(users, orders) {
  return users.map((user) => orders.filter((order) => order.userId === user.id && order.paid).length);
}

function after(users, orders) {
  const paidByUser = new Map();
  for (const order of orders) {
    if (order.paid) paidByUser.set(order.userId, (paidByUser.get(order.userId) ?? 0) + 1);
  }
  return users.map((user) => paidByUser.get(user.id) ?? 0);
}

module.exports = { N, makeInput, before, after };
