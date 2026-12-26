using System.Collections.Generic;
using System.Linq;

class BraceOnOwnLine
{
    void Match(List<User> users, List<Order> orders, List<int> blocked)
    {
        foreach (var user in users)
        {
            foreach (var order in orders) // expect: nested-loop
            {
                Use(user, order);
            }
            if (blocked.Contains(user.Id)) // expect: membership-in-loop
            {
                Use(user);
            }
        }
        orders.Sort();
    }

    void WalkOwnItems(List<Order> orders)
    {
        foreach (var order in orders)
        {
            foreach (var item in order.Items)
            {
                Use(item);
            }
        }
    }

    void DrainFromFront(List<int> queue)
    {
        while (queue.Count > 0)
        {
            queue.RemoveAt(0); // expect: list-shift-in-loop
        }
    }
}
