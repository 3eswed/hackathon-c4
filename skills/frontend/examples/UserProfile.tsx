// 1. Imports
import React from "react";
import styles from "./UserProfile.module.css";
import { useUserData } from "./useUserData"; // Custom Hook

// 2. Types/Interfaces
export interface UserProfileProps {
  userId: string;
}

/** 5. Component Docstring - Container component for user profile. */
export const UserProfile = ({ userId }: UserProfileProps) => {
  // 4. Hook Initialization
  const { user, isLoading, refetch } = useUserData(userId);

  // 5. Derived State
  const isAdmin = user?.role === "admin";

  // 6. Event Handlers
  const handleRefresh = React.useCallback(() => {
    refetch();
  }, [refetch]);

  // 7. Return Statement
  if (isLoading) {
    return <div className={styles.loading}>Loading...</div>;
  }

  if (!user) {
    return <div className={styles.error}>User not found.</div>;
  }

  // Purely presentational rendering logic down here
  return (
    <div className={styles.card}>
      <div className={styles.header}>
        <h2 className={styles.title}>{user.name}</h2>
        {isAdmin && <span className={styles.badge}>Admin</span>}
      </div>
      <button onClick={handleRefresh} className={styles.button}>
        Refresh
      </button>
    </div>
  );
};
