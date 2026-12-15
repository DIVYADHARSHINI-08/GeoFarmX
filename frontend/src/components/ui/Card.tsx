import type {
  HTMLAttributes,
} from "react";


export function Card({
  className = "",
  children,
  ...props
}: HTMLAttributes<HTMLElement>) {

  return (
    <section
      {...props}
      className={[
        "gf-card",
        className,
      ].filter(Boolean).join(" ")}
    >
      {children}
    </section>
  );
}