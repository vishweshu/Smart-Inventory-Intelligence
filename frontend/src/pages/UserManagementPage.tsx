import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldAlert, UserPlus } from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Button, Card, ConfirmModal, LoadingState, PageHeader, StatusBadge } from "../components/ui/DesignSystem";

export function UserManagementPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("Clarity123!");
  const [roleName, setRoleName] = useState("INVENTORY_PLANNER");
  const [department, setDepartment] = useState("Operations");
  const [error, setError] = useState("");

  const isAdmin = user?.role_name === "ADMIN";

  const { data: users, isLoading } = useQuery({
    queryKey: ["users"],
    queryFn: () => apiFetch<any[]>("/api/users"),
    enabled: isAdmin,
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/users", {
        method: "POST",
        body: JSON.stringify({ email, full_name: fullName, password, role_name: roleName, department }),
      }),
    onSuccess: () => {
      setCreateOpen(false);
      setEmail("");
      setFullName("");
      setError("");
      void qc.invalidateQueries({ queryKey: ["users"] });
    },
    onError: (err: any) => setError(err.message),
  });

  const toggleActiveMut = useMutation({
    mutationFn: ({ id, is_active }: { id: number; is_active: boolean }) =>
      apiFetch(`/api/users/${id}`, { method: "PATCH", body: JSON.stringify({ is_active }) }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["users"] }),
  });

  if (!isAdmin) {
    return (
      <div>
        <PageHeader title="User Management" description="Role-based account and permission administration." />
        <Card>
          <div className="flex items-center gap-3 text-sm text-slate-600 dark:text-slate-300">
            <ShieldAlert className="h-5 w-5 text-[#D97706]" />
            <span>Administrator privileges (ADMIN role) are required to manage users. Your active role is <strong>{user?.role_display}</strong>.</span>
          </div>
        </Card>
      </div>
    );
  }

  if (isLoading) return <LoadingState label="Loading users..." />;

  return (
    <div>
      <PageHeader
        title="User Management"
        description="Manage accounts, role assignments, and active access across ClarityStock AI."
        actions={
          <Button size="sm" onClick={() => setCreateOpen(true)}>
            <UserPlus className="h-4 w-4" /> Create User
          </Button>
        }
      />

      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                <th className="py-2.5 pr-3">Name</th>
                <th className="py-2.5 pr-3">Email</th>
                <th className="py-2.5 pr-3">Role</th>
                <th className="py-2.5 pr-3">Department</th>
                <th className="py-2.5 pr-3">Status</th>
                <th className="py-2.5">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(users || []).map((u) => (
                <tr key={u.id}>
                  <td className="py-2.5 pr-3 font-medium">
                    {u.full_name}
                  </td>
                  <td className="py-2.5 pr-3">{u.email}</td>
                  <td className="py-2.5 pr-3">{u.role_display}</td>
                  <td className="py-2.5 pr-3">{u.department}</td>
                  <td className="py-2.5 pr-3"><StatusBadge status={u.is_active ? "Healthy" : "Offline"} /></td>
                  <td className="py-2.5">
                    {u.id !== user?.id && (
                      <button
                        onClick={() => toggleActiveMut.mutate({ id: u.id, is_active: !u.is_active })}
                        className="text-[#2563EB] hover:underline"
                      >
                        {u.is_active ? "Disable" : "Enable"}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <ConfirmModal
        open={createOpen}
        title="Create Platform User"
        description="Assign an operational role with backend RBAC enforcement."
        confirmLabel="Create Account"
        loading={createMut.isPending}
        onConfirm={() => createMut.mutate()}
        onClose={() => setCreateOpen(false)}
      >
        <div className="space-y-3 text-xs">
          {error && <div className="text-[#DC2626]">{error}</div>}
          <input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Full Name" className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-slate-800 dark:border-slate-700" />
          <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Work Email" className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-slate-800 dark:border-slate-700" />
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-slate-800 dark:border-slate-700" />
          <select value={roleName} onChange={(e) => setRoleName(e.target.value)} className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-slate-800 dark:border-slate-700">
            <option value="INVENTORY_PLANNER">Inventory Planner</option>
            <option value="PROCUREMENT_MANAGER">Procurement Manager</option>
            <option value="OPERATIONS_MANAGER">Operations Manager</option>
            <option value="ADMIN">System Administrator</option>
          </select>
          <input value={department} onChange={(e) => setDepartment(e.target.value)} placeholder="Department" className="w-full rounded-lg border px-3 py-2 text-sm dark:bg-slate-800 dark:border-slate-700" />
        </div>
      </ConfirmModal>
    </div>
  );
}
