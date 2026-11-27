import React, { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Button, Card, PageHeader, StatusBadge } from "../components/ui/DesignSystem";

export function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [department, setDepartment] = useState(user?.department || "");
  const [saved, setSaved] = useState(false);

  const saveMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/auth/me", {
        method: "PATCH",
        body: JSON.stringify({ full_name: fullName, department }),
      }),
    onSuccess: async () => {
      await refreshUser();
      setSaved(true);
    },
  });

  return (
    <div>
      <PageHeader title="User Profile" description="Manage your ClarityStock AI profile details and role identity." />
      <Card className="max-w-xl" title={user?.email} subtitle={`Role: ${user?.role_display}`}>
        <div className="space-y-4 text-sm">
          <div className="flex items-center gap-2">
            <StatusBadge status={user?.role_name || ""} />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Full Name</label>
            <input
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Department</label>
            <input
              value={department}
              onChange={(e) => setDepartment(e.target.value)}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
          </div>
          {saved && <div className="text-xs text-[#16A34A] font-medium">Profile saved.</div>}
          <Button onClick={() => saveMut.mutate()} loading={saveMut.isPending}>
            <Save className="h-4 w-4" /> Save Profile
          </Button>
        </div>
      </Card>
    </div>
  );
}
