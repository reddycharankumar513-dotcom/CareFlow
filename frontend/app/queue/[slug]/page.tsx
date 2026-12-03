"use client";

import React from "react";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CareFlowAPI } from "@/services/api";
import { Badge, Card } from "@/components/ui";

export default function PublicQueuePage() {
  const params = useParams<{ slug: string }>();
  const slug = params?.slug || "racc-icu-rajahmundry";

  const { data, isLoading, error } = useQuery({
    queryKey: ["public-queue", slug],
    queryFn: () => CareFlowAPI.getPublicQueue(slug),
    refetchInterval: 10_000,
  });

  return (
    <div className="min-h-screen bg-[#0F2942] text-white p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex items-center justify-between border-b border-white/15 pb-4">
          <div>
            <h1 className="text-3xl font-bold">{data?.organization_name || "CareFlow Live Queue"}</h1>
            <p className="text-sm text-teal-300">Privacy-Safe Public Token Board (No Patient PHI Displayed)</p>
          </div>
          <Badge variant="teal">Auto-Refresh 10s</Badge>
        </div>

        {isLoading && <p className="text-slate-300">Loading active queue tokens...</p>}
        {error && <p className="text-rose-300">Unable to load queue: {(error as Error).message}</p>}

        <div className="grid sm:grid-cols-2 md:grid-cols-3 gap-4">
          {data?.tokens.map((tok) => (
            <Card key={tok.display_code} className="p-5 bg-white/10 border-white/15 text-white">
              <div className="flex items-center justify-between">
                <span className="text-3xl font-bold text-teal-300">{tok.display_code}</span>
                <Badge variant={tok.status === "called" ? "teal" : "warning"}>{tok.status.toUpperCase()}</Badge>
              </div>
              <p className="text-xs text-slate-300 mt-3">Estimated Wait: ~{tok.estimated_wait_minutes} mins</p>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
