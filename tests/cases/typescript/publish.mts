export async function publish(packages: string[]) {
  for (const name of packages) {
    await upload(name); // expect: await-in-loop
  }
}
