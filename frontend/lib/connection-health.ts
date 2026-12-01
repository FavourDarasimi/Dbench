import type { ConnectionFailureCategory } from "@/lib/types";

const FAILURE_LABELS: Record<ConnectionFailureCategory, string> = {
  credentials: "Credentials",
  network: "Network / host",
  ssl: "SSL / TLS",
  ssh: "SSH tunnel",
  other: "Connection check",
};

export function connectionFailureLabel(
  category?: ConnectionFailureCategory | "" | null
): string {
  return category ? FAILURE_LABELS[category] : FAILURE_LABELS.other;
}
