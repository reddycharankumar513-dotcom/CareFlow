"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useQuery } from "@tanstack/react-query";
import { Activity, AlertCircle } from "lucide-react";
import { CareFlowAPI } from "@/services/api";
import { useAuthStore } from "@/hooks/useAuthStore";
import { Badge, Button, Card } from "@/components/ui";

const loginSchema = z.object({
  email: z.string().email(),
  password: z.string().min(6),
});

type LoginValues = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const router = useRouter();
  const setSession = useAuthStore((s) => s.setSession);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "admin@raccicu.in", password: "" },
  });

  const demoQuery = useQuery({
    queryKey: ["demo-directory"],
    queryFn: () => CareFlowAPI.getDemoDirectory(),
  });

  const onSubmit = async (values: LoginValues) => {
    setErrorMsg(null);
    try {
      const res = await CareFlowAPI.login(values.email, values.password);
      setSession(res.access_token, res.user);
      router.push("/dashboard");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Login failed");
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-[#08121d] flex items-center justify-center p-6">
      <div className="max-w-5xl w-full grid lg:grid-cols-2 gap-6">
        <Card className="p-8 space-y-6">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-[#0F2942] flex items-center justify-center text-teal-400">
              <Activity className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-[#0F2942] dark:text-white">CareFlow Sign In</h1>
              <p className="text-xs text-slate-500">Multi-tenant authenticated healthcare workspace</p>
            </div>
          </div>

          {errorMsg && (
            <div className="flex items-center gap-2 rounded-lg bg-rose-50 border border-rose-200 p-3 text-sm text-rose-700">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div>
              <label className="block text-sm font-medium mb-1">Email</label>
              <input
                {...register("email")}
                type="email"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                placeholder="doctor@raccicu.in"
              />
              {errors.email && <p className="text-xs text-rose-600 mt-1">{errors.email.message}</p>}
            </div>

            <div>
              <label className="block text-sm font-medium mb-1">Password</label>
              <input
                {...register("password")}
                type="password"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                placeholder="Enter password (dev seed: CareFlow@2026)"
              />
              {errors.password && <p className="text-xs text-rose-600 mt-1">{errors.password.message}</p>}
            </div>

            <Button type="submit" variant="teal" className="w-full" disabled={isSubmitting}>
              {isSubmitting ? "Signing in..." : "Sign In"}
            </Button>
          </form>
        </Card>

        <Card className="p-6 space-y-4 max-h-[540px] overflow-y-auto">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-[#0F2942] dark:text-white">Synthetic Role Directory (20 Roles)</h2>
            <Badge variant="teal">Demo Seed</Badge>
          </div>
          <p className="text-xs text-slate-500">
            Select any synthetic demonstration account below to pre-fill its email, then enter your development password.
          </p>
          <div className="space-y-2">
            {demoQuery.data?.accounts.map((acc) => (
              <button
                key={`${acc.email}-${acc.role_key}`}
                type="button"
                onClick={() => setValue("email", acc.email)}
                className="w-full text-left rounded-lg border border-slate-200 dark:border-slate-800 p-2.5 hover:border-teal-500 transition-colors flex items-center justify-between gap-2"
              >
                <div>
                  <div className="text-sm font-medium text-[#0F2942] dark:text-white">{acc.full_name}</div>
                  <div className="text-xs text-slate-500">
                    {acc.email} • {acc.organization_name}
                  </div>
                </div>
                <Badge variant="navy">{acc.role_name}</Badge>
              </button>
            ))}
            {demoQuery.isLoading && <p className="text-xs text-slate-500">Loading directory from API...</p>}
          </div>
        </Card>
      </div>
    </div>
  );
}
