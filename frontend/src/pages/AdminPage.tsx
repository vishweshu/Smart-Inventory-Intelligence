import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Shield, Users } from "lucide-react";
import { ErrorState, LoadingState, PageHeader, StatusBadge } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { apiRequest, formatDateTimeShort } from "../services/api";

export const AdminPage: React.FC = () => {
  const { hasRole } = useAuth();
  const queryClient = useQueryClient();
  const isAdmin = hasRole("ADMINISTRATOR");

  const { data: users } = useQuery({
    queryKey: ["admin-users"],
    queryFn: () => apiRequest<any[]>("/admin/users"),
    enabled: isAdmin,
  });

  const { data: logs, isLoading, error, refetch } = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () => apiRequest<any[]>("/admin/audit-logs"),
  });

  const roleMutation = useMutation({
    mutationFn: ({ id, role_name }: { id: number; role_name: string }) =>
      apiRequest(`/admin/users/${id}`, { method: "POST", body: JSON.stringify({ role_name }) }),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  if (isLoading) return <LoadingState label="Loading governance and audit logs..." />;
  if (error) return <ErrorState message={(error as Error).message} onRetry={() => refetch()} />;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Administration & Governance Audit Trail"
        subtitle="Role-based user management and immutable operational audit logs"
      />

      {isAdmin ? (
        <div className="panel p-4 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-400">
            <Users className="h-4 w-4" /> User & Role Access Control
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#1B253B] text-[11px] uppercase text-slate-400">
                  <th className="py-2 px-3">Username</th>
                  <th className="py-2 px-3">Full Name</th>
                  <th className="py-2 px-3">Email</th>
                  <th className="py-2 px-3">Role</th>
                  <th className="py-2 px-3">Last Login</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1B253B]/70">
                {(users || []).map((u) => (
                  <tr key={u.id}>
                    <td className="py-2 px-3 font-mono font-bold text-white">{u.username}</td>
                    <td className="py-2 px-3 text-slate-200">{u.full_name}</td>
                    <td className="py-2 px-3 text-slate-400">{u.email}</td>
                    <td className="py-2 px-3">
                      <select
                        value={u.role}
                        onChange={(e) => roleMutation.mutate({ id: u.id, role_name: e.target.value })}
                        className="px-2 py-1 rounded bg-[#090E1B] border border-[#1B253B] text-xs text-cyan-300 font-mono"
                      >
                        <option value="ADMINISTRATOR">ADMINISTRATOR</option>
                        <option value="INVENTORY_PLANNER">INVENTORY_PLANNER</option>
                        <option value="PROCUREMENT_MANAGER">PROCUREMENT_MANAGER</option>
                        <option value="OPERATIONS_MANAGER">OPERATIONS_MANAGER</option>
                      </select>
                    </td>
                    <td className="py-2 px-3 font-mono text-slate-400">{formatDateTimeShort(u.last_login_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : (
        <div className="panel p-4 text-xs text-amber-300 border-amber-500/30">
          User management is restricted to <strong>ADMINISTRATOR</strong> role. Showing audit trail below.
        </div>
      )}

      <div className="panel p-4 space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
          <Shield className="h-4 w-4 text-blue-400" /> Security & Operations Audit Log
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-[#1B253B] text-[11px] uppercase text-slate-400">
                <th className="py-2 px-3">Timestamp</th>
                <th className="py-2 px-3">Actor</th>
                <th className="py-2 px-3">Role</th>
                <th className="py-2 px-3">Action</th>
                <th className="py-2 px-3">Entity</th>
                <th className="py-2 px-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1B253B]/70">
              {(logs || []).map((l) => (
                <tr key={l.id}>
                  <td className="py-2 px-3 font-mono text-slate-400">{formatDateTimeShort(l.created_at)}</td>
                  <td className="py-2 px-3 font-mono text-white">{l.actor_username}</td>
                  <td className="py-2 px-3"><StatusBadge status={l.actor_role} /></td>
                  <td className="py-2 px-3 font-mono text-cyan-300">{l.action}</td>
                  <td className="py-2 px-3 font-mono text-slate-300">{l.entity_type}:{l.entity_id}</td>
                  <td className="py-2 px-3 font-mono text-[11px] text-slate-400">{JSON.stringify(l.details)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
