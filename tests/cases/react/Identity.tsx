export function Orders({ rows, user }: Props) {
  const Row = ({ row }: RowProps) => <li>{row.name}</li>; // expect: render-identity-churn
  const value = useMemo(() => ({ user }), [user]);
  return (
    <UserContext.Provider value={{ user }}> {/* expect: render-identity-churn */}
      {rows.map((row) => (
        <Row key={Math.random()} row={row} /> // expect: render-identity-churn
      ))}
      <UserContext.Provider value={value}>
        {rows.map((row) => (
          <Row key={row.id} row={row} />
        ))}
      </UserContext.Provider>
    </UserContext.Provider>
  );
}

export function Session({ user, stable }: Props) {
  const handleLogout = () => logout(user);
  return (
    <UserContext.Provider
      value={{ user }} // expect: render-identity-churn
    >
      <ThemeContext.Provider
        value={stable}
      >
        <Badge
          value={{ user }}
          onClick={handleLogout}
        />
      </ThemeContext.Provider>
    </UserContext.Provider>
  );
}

export function useIds() {
  const id = useRef(crypto.randomUUID());
  return id;
}

export function DatePicker(props: Props) {
  return (
    <PickerContext value={{ ...props }}> {/* expect: render-identity-churn */}
      <OtherContext value={props.other}>{props.children}</OtherContext>
    </PickerContext>
  );
}
