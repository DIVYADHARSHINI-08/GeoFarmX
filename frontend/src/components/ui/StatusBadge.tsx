import type {
  ReactNode,
} from "react";


type StatusVariant =
  | "success"
  | "warning"
  | "danger"
  | "info"
  | "neutral";


interface StatusBadgeProps {

  variant?: StatusVariant;

  children: ReactNode;
}


export function StatusBadge({
  variant = "neutral",
  children,
}: StatusBadgeProps) {

  return (
    <span
      className={
        `gf-status gf-status--${variant}`
      }
    >
      <span
        className="gf-status-dot"
        aria-hidden="true"
      />

      {children}
    </span>
  );
}