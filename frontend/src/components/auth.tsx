"use client";
import useSWR from "swr";
import { api, User } from "@/lib/api";

export function useUser() {
  const { data, error, isLoading, mutate } = useSWR<User>("/api/auth/me", (p: string) => api<User>(p), { shouldRetryOnError: false, revalidateOnFocus: false });
  return { user: data, error, isLoading, mutate };
}
