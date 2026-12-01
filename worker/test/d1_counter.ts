/** Counts D1 statements at the binding boundary without changing query results. */
export interface D1Counts {
  statements: number;
  batchCalls: number;
}

export function countD1(db: D1Database, counts: D1Counts): D1Database {
  return new Proxy(db, {
    get(target, property) {
      const value = Reflect.get(target, property, target) as unknown;
      if (property === "prepare" && typeof value === "function") {
        return (...args: unknown[]) => countStatement(Reflect.apply(value, target, args) as D1PreparedStatement, counts);
      }
      if (property === "batch" && typeof value === "function") {
        return async (statements: D1PreparedStatement[]) => {
          counts.batchCalls += 1;
          counts.statements += statements.length;
          return Reflect.apply(value, target, [statements]) as ReturnType<D1Database["batch"]>;
        };
      }
      if (property === "exec" && typeof value === "function") {
        return (...args: unknown[]) => {
          counts.statements += 1;
          return Reflect.apply(value, target, args);
        };
      }
      return typeof value === "function" ? value.bind(target) : value;
    },
  });
}

function countStatement(statement: D1PreparedStatement, counts: D1Counts): D1PreparedStatement {
  return new Proxy(statement, {
    get(target, property) {
      const value = Reflect.get(target, property, target) as unknown;
      if (property === "bind" && typeof value === "function") {
        return (...args: unknown[]) => countStatement(Reflect.apply(value, target, args) as D1PreparedStatement, counts);
      }
      if (["first", "all", "run", "raw"].includes(String(property)) && typeof value === "function") {
        return (...args: unknown[]) => {
          counts.statements += 1;
          return Reflect.apply(value, target, args);
        };
      }
      return typeof value === "function" ? value.bind(target) : value;
    },
  });
}
