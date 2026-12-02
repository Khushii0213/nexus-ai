import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
type Props = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  asChild?: boolean;
};
export const Button = React.forwardRef<HTMLButtonElement, Props>(
  ({ asChild = false, className = "", ...props }, ref) => {
    const Component = asChild ? Slot : "button";
    return <Component ref={ref} className={"button " + className} {...props} />;
  },
);
Button.displayName = "Button";
