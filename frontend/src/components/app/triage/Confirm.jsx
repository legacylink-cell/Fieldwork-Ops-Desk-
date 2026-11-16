import { AlertDialog, AlertDialogContent, AlertDialogHeader, AlertDialogTitle, AlertDialogDescription, AlertDialogFooter, AlertDialogCancel, AlertDialogAction } from "@/components/ui/alert-dialog";

export const Confirm = ({ open, text, note, confirmLabel, onConfirm, onCancel, testid }) => (
  <AlertDialog open={open} onOpenChange={(o) => !o && onCancel()}>
    <AlertDialogContent className="rounded-none bg-paper border border-ink max-w-[92vw] sm:max-w-md" data-testid={testid}>
      <AlertDialogHeader>
        <AlertDialogTitle className="display text-2xl font-medium text-left" data-testid={`${testid}-text`}>{text}</AlertDialogTitle>
        <AlertDialogDescription className="text-ink-2 text-left">{note}</AlertDialogDescription>
      </AlertDialogHeader>
      <AlertDialogFooter className="gap-2">
        <AlertDialogCancel className="btn-line rounded-none mt-0" data-testid={`${testid}-cancel`}>Cancel</AlertDialogCancel>
        <AlertDialogAction className="btn-accent rounded-none" onClick={onConfirm} data-testid={`${testid}-confirm`}>{confirmLabel}</AlertDialogAction>
      </AlertDialogFooter>
    </AlertDialogContent>
  </AlertDialog>
);
