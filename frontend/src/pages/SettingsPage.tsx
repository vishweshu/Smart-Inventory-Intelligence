import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { apiFetch } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Button, Card, LoadingState, PageHeader } from "../components/ui/DesignSystem";

export function SettingsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const isAdmin = user?.role_name === "ADMIN";
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState("");

  const { data: settings, isLoading } = useQuery({
    queryKey: ["system-settings"],
    queryFn: () => apiFetch<any[]>("/api/settings"),
  });

  const { data: audits } = useQuery({
    queryKey: ["audit-logs"],
    queryFn: () => apiFetch<any[]>("/api/audit-logs"),
    enabled: isAdmin,
  });

  const saveMut = useMutation({
    mutationFn: ({ key, value }: { key: string; value: any }) =>
      apiFetch(`/api/settings/${key}`, { method: "PUT", body: JSON.stringify({ value }) }),
    onSuccess: (_res, vars) => {
      setFeedback(`Updated setting '${vars.key}'.`);
      void qc.invalidateQueries({ queryKey: ["system-settings"] });
    },
    onError: (err: any) => setFeedback(err.message),
  });

  if (isLoading) return <LoadingState label="Loading platform settings..." />;

  return (
    <div>
      <PageHeader
        title="System Settings & Audit Trail"
        description="Configure allocation policies, uncertainty thresholds, feed heartbeat limits, and alert rules."
      />

      {feedback && (
        <div className="mb-4 rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs font-medium text-[#172554]">
          {feedback}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-6">
        {(settings || []).map((s) => {
          const rawVal = drafts[s.key] ?? JSON.stringify(s.value, null, 2);
          return (
            <Card key={s.key} title={s.key} subtitle={s.description}>
              <textarea
                rows={4}
                readOnly={!isAdmin}
                value={rawVal}
                onChange={(e) => setDrafts((prev) => ({ ...prev, [s.key]: e.target.value }))}
                className="w-full rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 p-3 font-mono text-xs"
              />
              {isAdmin && (
                <div className="mt-2 flex justify-end">
                  <Button
                    size="sm"
                    onClick={() => {
                      try {
                        saveMut.mutate({ key: s.key, value: JSON.parse(rawVal) });
                      } catch {
                        setFeedback(`Invalid JSON in '${s.key}'.`);
                      }
                    }}
                  >
                    <Save className="h-3.5 w-3.5" /> Save Setting
                  </Button>
                </div>
              )}
            </Card>
          );
        })}
      </div>

      {isAdmin && (
        <Card title="Security & Operational Audit Logs" subtitle="Immutable log of logins, allocations, proposals, and admin actions">
          <div className="overflow-x-auto max-h-80 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 pr-3">Actor</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2">Entity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {(audits || []).map((a) => (
                  <tr key={a.id}>
                    <td className="py-2 pr-3 text-slate-500">{new Date(a.created_at).toLocaleString()}</td>
                    <td className="py-2 pr-3">{a.user_email}</td>
                    <td className="py-2 pr-3">{a.user_role}</td>
                    <td className="py-2 pr-3 font-medium">{a.action}</td>
                    <td className="py-2">{a.entity_type} {a.entity_id || ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
