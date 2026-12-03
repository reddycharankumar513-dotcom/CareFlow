"use client";
import { ReactNode } from "react";
import { WorkspaceShell } from "@/components/WorkspaceShell";
export { useOperations } from "@/hooks/useOperations";
export type { Notice } from "@/hooks/useOperations";
export const inputClass="w-full rounded-lg border border-slate-300 bg-white p-2.5 text-sm text-slate-900 focus:outline-teal-600";
export const buttonClass="rounded-lg bg-teal-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-800 disabled:opacity-40";
export function OperationsShell({title,description,children}:{title:string;description:string;children:ReactNode}){
 return <WorkspaceShell title={title} description={description}>{children}</WorkspaceShell>;
}
