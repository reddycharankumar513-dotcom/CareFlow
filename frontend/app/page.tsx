"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { motion } from "framer-motion";
import { Activity, Building2, Cpu, ShieldCheck, Stethoscope } from "lucide-react";
import { Badge, Button, Card } from "@/components/ui";

const CareFlow3DHero = dynamic(
  () => import("@/components/CareFlow3DHero").then((m) => m.CareFlow3DHero),
  { ssr: false }
);

const PLANS = [
  { name: "Clinic Plan", price: "₹4,999/mo", features: "Appointments, Patient EHR, Basic Billing, Basic AI Assistant" },
  { name: "Hospital Plan", price: "₹19,999/mo", features: "Full Hospital ERP, Pharmacy FEFO, LIMS, HR & Analytics" },
  { name: "Advanced AI Hospital", price: "₹39,999/mo", features: "15-Agent LangGraph, n8n Automation, RAG KB, EN/TE/HI Voice" },
  { name: "Enterprise Plan", price: "₹74,999/mo", features: "Multi-Branch, ICU Management, Custom Integrations, Dedicated Infra" },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 to-white dark:from-[#08121d] dark:to-[#0b1623]">
      <header className="border-b border-slate-200/80 dark:border-slate-800 bg-white/80 dark:bg-slate-950/80 backdrop-blur sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-lg bg-[#0F2942] flex items-center justify-center text-teal-400">
              <Activity className="h-5 w-5" />
            </div>
            <div>
              <span className="font-bold text-lg text-[#0F2942] dark:text-white">CareFlow</span>
              <span className="ml-2 text-xs text-teal-600 dark:text-teal-400 font-medium">Healthcare SaaS</span>
            </div>
          </div>
          <nav className="flex items-center gap-3">
            <Link href="/queue/racc-icu-rajahmundry">
              <Button variant="outline">Public Queue Display</Button>
            </Link>
            <Link href="/login">
              <Button variant="teal">Sign In to Workspace</Button>
            </Link>
          </nav>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-14 space-y-16">
        <section className="grid lg:grid-cols-2 gap-10 items-center">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4 }}
            className="space-y-6"
          >
            <Badge variant="teal">Illustrative Tenant: RACC ICU Hospital, Rajahmundry (Synthetic Demo)</Badge>
            <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-[#0F2942] dark:text-white leading-tight">
              Intelligent Multi-Tenant Hospital ERP &amp; Agentic Automation
            </h1>
            <p className="text-slate-600 dark:text-slate-300 text-lg leading-relaxed">
              Unify ICU critical care, zero-barrier emergency triage, FEFO pharmacy dispensing, NABL-ready LIMS,
              deterministic GST billing, and a 15-agent LangGraph AI supervisor with strict human-in-the-loop safety.
            </p>
            <div className="flex flex-wrap gap-3">
              <Link href="/login">
                <Button variant="primary">Launch Role Dashboard</Button>
              </Link>
              <Link href="/queue/racc-icu-rajahmundry">
                <Button variant="outline">View RACC Live Token Queue</Button>
              </Link>
            </div>
          </motion.div>

          <CareFlow3DHero />
        </section>

        <section className="grid md:grid-cols-4 gap-5">
          {[
            { icon: Building2, title: "Zero-Trust Multi-Tenancy", desc: "PostgreSQL RLS + membership validation across hospitals, clinics, pharmacies & labs." },
            { icon: Stethoscope, title: "Critical Care & ER", desc: "ICU beds, emergency intake with zero payment block, ambulance dispatch & OT checklists." },
            { icon: Cpu, title: "15-Agent LangGraph AI", desc: "Supervisor routing, EN/TE/HI assistant, RAG citations & mandatory HITL approval gates." },
            { icon: ShieldCheck, title: "Deterministic Finance", desc: "Multi-rate GST, Razorpay HMAC webhook idempotency & append-only audit/financial ledgers." },
          ].map((item) => (
            <Card key={item.title} className="p-5 space-y-2.5">
              <item.icon className="h-6 w-6 text-[#0D9488]" />
              <h3 className="font-semibold text-[#0F2942] dark:text-white">{item.title}</h3>
              <p className="text-sm text-slate-600 dark:text-slate-400">{item.desc}</p>
            </Card>
          ))}
        </section>

        <section className="space-y-5"><h2 className="text-2xl font-bold text-[#0F2942] dark:text-white">One connected CareFlow workspace</h2><p className="text-slate-500">Your hospital ERP, appointments, medicine stock and operational agents share the same organization, sign-in and records.</p><div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">{[{href:"/appointments",title:"Appointments",text:"Live doctor slots, booking and rescheduling"},{href:"/pharmacy",title:"Pharmacy stock",text:"Batch inventory, dispensing and replenishment"},{href:"/notifications",title:"Notifications",text:"Hospital notices and linked stock alerts"},{href:"/agents",title:"Multi-agent workflows",text:"Coordinated tools and staff approval gates"}].map(item=><Link key={item.href} href={item.href} className="rounded-xl border border-slate-200 dark:border-slate-700 p-5 hover:border-teal-500"><h3 className="font-semibold text-teal-700 dark:text-teal-300">{item.title}</h3><p className="text-sm text-slate-500 mt-2">{item.text}</p></Link>)}</div><Link href="/dashboard" className="inline-block text-teal-700 dark:text-teal-300 underline">Open the unified hospital dashboard</Link></section>

        <section className="space-y-6">
          <div className="flex items-center justify-between">
            <h2 className="text-2xl font-bold text-[#0F2942] dark:text-white">SaaS Subscription Plans</h2>
            <Badge variant="navy">Multi-Organization Ready</Badge>
          </div>
          <div className="grid md:grid-cols-4 gap-5">
            {PLANS.map((plan) => (
              <Card key={plan.name} className="p-5 flex flex-col justify-between space-y-4">
                <div className="space-y-2">
                  <h3 className="font-semibold text-lg text-[#0F2942] dark:text-white">{plan.name}</h3>
                  <p className="text-2xl font-bold text-[#0D9488]">{plan.price}</p>
                  <p className="text-sm text-slate-600 dark:text-slate-400">{plan.features}</p>
                </div>
                <Link href="/login">
                  <Button variant="outline" className="w-full">
                    Explore Workspace
                  </Button>
                </Link>
              </Card>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
