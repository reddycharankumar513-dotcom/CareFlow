"use client";
import { useQuery } from "@tanstack/react-query";
import { useAuthStore } from "@/hooks/useAuthStore";
import { apiFetch } from "@/services/api";

export type Notice = {id:string;kind:string;title:string;summary:string;href:string;status:string;created_at:string;source?:string};
export function useOperations() {
 const token=useAuthStore(s=>s.token);
 const organization=useAuthStore(s=>s.activeOrganizationId);
 const user=useAuthStore(s=>s.user);
 const scope=["operations",organization,user?.id];
 const access=useQuery({queryKey:[...scope,"access"],queryFn:()=>apiFetch<{permissions:Record<string,boolean>;user_id:string}>("/operations/access"),enabled:!!token&&!!organization});
 return {token,organization,scope,permissions:access.data?.permissions??{},userId:access.data?.user_id,accessError:access.error,accessLoading:access.isLoading};
}
