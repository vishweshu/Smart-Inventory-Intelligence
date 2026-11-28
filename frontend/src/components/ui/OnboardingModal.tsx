import React from "react";
import { createPortal } from "react-dom";
import { CheckCircle2, Layers, MessageSquareWarning, ShieldCheck, Truck, X } from "lucide-react";
import { Button } from "./DesignSystem";

export function OnboardingModal({ open, onClose, onComplete }: { open: boolean; onClose: () => void; onComplete?: () => void }) {
  React.useEffect(() => {
    if (open) {
      const originalOverflow = document.body.style.overflow;
      document.body.style.overflow = "hidden";
      return () => {
        document.body.style.overflow = originalOverflow;
      };
    }
  }, [open]);

  const concepts = [
    {
      icon: Layers,
      title: "Net Availability Formula",
      body: "Net Availability = On-hand + Confirmed Incoming − Allocated. Draft or unconfirmed purchase orders are never counted as guaranteed supply.",
    },
    {
      icon: Truck,
      title: "Customer Request Date (CRD) & Delivery Risk",
      body: "ClarityStock compares your Projected Ship Date (materials ready + production + shipping) against each order's CRD to flag ON TRACK through CRITICAL risk early.",
    },
    {
      icon: MessageSquareWarning,
      title: "Why Clarification Is Required",
      body: "If an instruction like 'Prioritize urgent orders' or 'Order enough RM-102' is ambiguous, the AI pauses and asks you to confirm meaning rather than silently guessing.",
    },
    {
      icon: ShieldCheck,
      title: "Human-Approved Purchase Orders",
      body: "AI proposals always enter Pending Approval. No purchase order is confirmed or emailed to a supplier without explicit authorized human approval.",
    },
  ];

  if (!open || typeof document === "undefined") return null;

  return createPortal(
    <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-slate-900/60 p-4 sm:p-6 backdrop-blur-xs overflow-y-auto">
      <div className="w-full max-w-2xl rounded-2xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-2xl overflow-hidden max-h-[85vh] flex flex-col my-auto animate-scale-in">
        <div className="flex items-center justify-between bg-[#172554] px-6 py-4 text-white shrink-0">
          <div>
            <h2 className="text-lg font-semibold">Welcome to ClarityStock AI</h2>
            <p className="text-xs text-blue-200">Understand Clearly. Predict Early. Act Confidently.</p>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-blue-200 hover:bg-white/10 hover:text-white">
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="p-6 space-y-4 overflow-y-auto flex-1">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {concepts.map((c) => {
              const Icon = c.icon;
              return (
                <div key={c.title} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/50 p-4">
                  <div className="flex items-center gap-2 text-[#172554] dark:text-blue-300 font-semibold text-sm mb-1.5">
                    <Icon className="h-4 w-4 text-[#2563EB]" />
                    {c.title}
                  </div>
                  <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">{c.body}</p>
                </div>
              );
            })}
          </div>
          <div className="rounded-lg border border-blue-200 dark:border-blue-900 bg-blue-50/60 dark:bg-blue-950/40 px-4 py-3 text-xs text-slate-700 dark:text-slate-200">
            <strong>Try the live RM-102 scenario:</strong> RM-102 starts with 100 On-hand + 50 Confirmed Incoming − 120 Allocated = 30 Net Available, while order ORD-1005 needs 60 units (30-unit shortage). Open <em>Inventory</em>, <em>AI Copilot</em>, or <em>Recommendations</em> to explore!
          </div>
        </div>
        <div className="flex items-center justify-end gap-2 border-t border-slate-100 dark:border-slate-800 px-6 py-4 bg-slate-50/60 dark:bg-slate-800/40 rounded-b-2xl shrink-0">
          <Button
            variant="primary"
            onClick={() => {
              if (onComplete) onComplete();
              onClose();
            }}
          >
            <CheckCircle2 className="h-4 w-4" />
            Got it, start exploring
          </Button>
        </div>
      </div>
    </div>,
    document.body
  );
}
