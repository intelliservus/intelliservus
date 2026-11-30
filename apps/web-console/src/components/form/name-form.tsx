import { useState } from 'react';
import { FormProvider, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { ApiError } from '@/api/errors';
import { FormField } from '@/components/form/form-field';
import { applyServerFieldErrors } from '@/components/form/server-errors';
import { Button } from '@/components/ui/button';

const nameSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, '请输入名称')
    .max(100, '最多 100 个字符'),
});

type NameFormValues = z.infer<typeof nameSchema>;

type NameFormProps = {
  label: string;
  submitLabel: string;
  placeholder?: string;
  defaultName?: string;
  onSubmit: (name: string) => Promise<void>;
  onSuccess?: () => void;
};

export function NameForm({
  label,
  submitLabel,
  placeholder,
  defaultName = '',
  onSubmit,
  onSuccess,
}: NameFormProps) {
  const form = useForm<NameFormValues>({
    resolver: zodResolver(nameSchema),
    defaultValues: { name: defaultName },
  });
  const [formError, setFormError] = useState<string | null>(null);

  const submit = form.handleSubmit(async ({ name }) => {
    setFormError(null);
    try {
      await onSubmit(name.trim());
      onSuccess?.();
    } catch (error) {
      if (!applyServerFieldErrors(form.setError, error)) {
        setFormError(
          error instanceof ApiError ? error.message : '操作失败，请稍后重试',
        );
      }
    }
  });

  return (
    <FormProvider {...form}>
      <form className="space-y-4" onSubmit={submit} noValidate>
        <FormField<NameFormValues> name="name" label={label} placeholder={placeholder} />
        {formError && (
          <p role="alert" className="text-sm text-destructive">
            {formError}
          </p>
        )}
        <Button type="submit" disabled={form.formState.isSubmitting}>
          {form.formState.isSubmitting ? '提交中…' : submitLabel}
        </Button>
      </form>
    </FormProvider>
  );
}
