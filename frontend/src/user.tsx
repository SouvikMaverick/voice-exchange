import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, getUserId, setUserId } from "./api";
import type { User } from "./types";

interface Ctx {
  users: User[];
  user: User | null;
  switchUser: (id: number) => void;
  error: string | null;
}

const UserContext = createContext<Ctx>({ users: [], user: null, switchUser: () => {}, error: null });
export const useUser = () => useContext(UserContext);

export function UserProvider({ children }: { children: ReactNode }) {
  const [users, setUsers] = useState<User[]>([]);
  const [uid, setUid] = useState<number | null>(getUserId());
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<User[]>("/users")
      .then((list) => {
        setUsers(list);
        if (!list.some((u) => u.id === getUserId()) && list.length) {
          setUserId(list[0].id);
          setUid(list[0].id);
        }
      })
      .catch((e) => setError(e.message));
  }, []);

  const switchUser = useCallback((id: number) => {
    setUserId(id);
    setUid(id);
  }, []);

  const user = users.find((u) => u.id === uid) ?? null;
  // Remount the page tree on user change so every view refetches with the new identity.
  return (
    <UserContext.Provider value={{ users, user, switchUser, error }}>
      <div key={uid ?? "none"}>{children}</div>
    </UserContext.Provider>
  );
}
