import { RoleDashboardView } from "@/dashboards/RoleDashboardView";

export default async function DashboardPage({searchParams}:{searchParams:Promise<{section?:string}>}) {
 const {section}=await searchParams;
 return <RoleDashboardView section={section}/>;
}
