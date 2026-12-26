<?php

function saveAll(array $rows): void
{
    foreach ($rows as $row) {
        $options = [];
        $row = array_merge($row, defaults());
        if ($row["parent"]) {
            $options = array_merge($options, $row["options"]);
        }
        save($row, $options);
    }
}

function tags(array $users): array
{
    foreach ($users as $user) {
        $tags = [];
        foreach ($user->posts as $post) {
            $tags = array_merge($tags, $post->tags); // expect: quadratic-accumulation
        }
        save($tags);
    }
}

function restricted(array $rows, array $columns): array
{
    foreach ($rows as $row) {
        if (isset($row["columns"])) {
            $columns = array_merge($columns, $row["columns"]); // expect: quadratic-accumulation
        }
    }
    return $columns;
}
