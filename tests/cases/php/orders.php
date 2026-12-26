<?php

# files /* here
function matchUsers(array $orders, array $users, array $blocked): void
{
    foreach ($orders as $order) {
        foreach ($order->items as $item) {
            echo $item;
        }
        foreach ($order['labels'] as $key => $label) {
            echo $label;
        }
        foreach ($users as $user) { // expect: nested-loop
            echo $user;
        }
        if (in_array($order->id, $blocked)) { // expect: membership-in-loop
            continue;
        }
    }
}

function collect(array $providers, array $queue): array
{
    $services = [];
    foreach ($providers as $provider) {
        $services = array_merge($services, $provider->provides()); // expect: quadratic-accumulation
    }
    while ($queue) {
        $services[] = array_shift($queue); // expect: list-shift-in-loop
    }
    return $services;
}
