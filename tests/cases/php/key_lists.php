<?php

function isManaged(string $type, array $types): bool
{
    return in_array($type, array_keys($types)); // expect: key-list-for-lookup
}

function isKnown(Request $request, array $settings): bool
{
    if (!in_array($request->get('type'), array_keys($this->types($settings)), true)) { // expect: key-list-for-lookup
        return false;
    }
    return in_array($request->type, array_values($settings));
}

function hasAdmin(array $roles): bool
{
    return in_array(3, array_keys($roles, 'admin'));
}
