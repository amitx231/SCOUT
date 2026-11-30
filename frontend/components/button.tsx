import { Slot } from "@radix-ui/react-slot";
import type { ComponentProps } from "react";

type Props = ComponentProps<"button"> & { asChild?: boolean; variant?: "primary" | "secondary" | "ghost" | "danger" };

export function Button({ asChild, variant = "secondary", className = "", ...props }: Props) {
  const Comp = asChild ? Slot : "button";
  return <Comp className={`button button-${variant} ${className}`} {...props} />;
}
