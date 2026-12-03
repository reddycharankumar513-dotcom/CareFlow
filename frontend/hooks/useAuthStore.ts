"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { UserProfile } from "@/types/careflow";

interface AuthState {
  token: string | null;
  user: UserProfile | null;
  activeOrganizationId: string | null;
  activeRoleKey: string | null;
  darkMode: boolean;
  setSession: (token: string, user: UserProfile) => void;
  switchOrganization: (orgId: string) => void;
  toggleDarkMode: () => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      token: null,
      user: null,
      activeOrganizationId: null,
      activeRoleKey: null,
      darkMode: false,
      setSession: (token, user) => {
        const defaultMem = user.memberships.find((m) => m.is_default) ?? user.memberships[0];
        set({
          token,
          user,
          activeOrganizationId: defaultMem ? defaultMem.organization_id : null,
          activeRoleKey: user.is_super_admin
            ? "platform_super_admin"
            : defaultMem
              ? defaultMem.role_key
              : "patient",
        });
      },
      switchOrganization: (orgId) => {
        const user = get().user;
        const mem = user?.memberships.find((m) => m.organization_id === orgId);
        if (mem) {
          set({ activeOrganizationId: mem.organization_id, activeRoleKey: mem.role_key });
        }
      },
      toggleDarkMode: () => set((s) => ({ darkMode: !s.darkMode })),
      logout: () =>
        set({
          token: null,
          user: null,
          activeOrganizationId: null,
          activeRoleKey: null,
        }),
    }),
    { name: "careflow-session" }
  )
);
