// 1. Imports
import { useState, useCallback, useEffect } from "react";

// 2. Types/Interfaces
export interface UserData {
  id: string;
  name: string;
  role: "admin" | "user";
}

/** 5. Hook Docstring - Encapsulates user data fetching and management. */
export const useUserData = (userId: string) => {
  // 4. Local State
  const [user, setUser] = useState<UserData | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  // 6. Callbacks
  const fetchUser = useCallback(async () => {
    setIsLoading(true);
    try {
      // Mock API call
      const response = await Promise.resolve({
        id: userId,
        name: "Jane Doe",
        role: "admin" as const,
      });
      setUser(response);
    } catch (error) {
      console.error("Failed to fetch user data:", error);
    } finally {
      setIsLoading(false);
    }
  }, [userId]);

  // Side Effects
  useEffect(() => {
    fetchUser();
  }, [fetchUser]);

  // 7. Return Statement
  return { user, isLoading, refetch: fetchUser };
};
