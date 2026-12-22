import * as React from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from '../../lib/utils';

const badgeVariants = cva(
  'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium whitespace-nowrap transition-colors',
  {
    variants: {
      variant: {
        default: 'border-focus/25 bg-focus/10 text-focus',
        secondary: 'border-border bg-surface-muted/80 text-ink-muted',
        outline: 'border-border bg-transparent text-ink',
        success: 'border-good/25 bg-good/10 text-good',
        orange: 'border-orange-500/30 bg-orange-500/12 text-orange-600 dark:text-orange-400',
        warning: 'border-spark/25 bg-spark/10 text-spark',
        destructive: 'border-weak/25 bg-weak/10 text-weak',
      },
    },
    defaultVariants: {
      variant: 'secondary',
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
