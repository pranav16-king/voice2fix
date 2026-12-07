import React, { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { CheckCircle2, KeyRound, Mail, Send } from 'lucide-react';
import { toast } from 'sonner';
import { updateDepartmentEmail } from '../../api/department';
import { getApiErrorMessage } from '../../api/client';
import { useAuthStore } from '../../store/auth';
import { Tr, useTr } from '../../i18n/TranslatorProvider';
import { Button, Input, Modal } from '../../components/ui/Primitives';

const changeEmailSchema = z.object({
  new_email: z.string().trim().email('Enter a valid email address'),
  current_password: z.string().min(1, 'Current password is required'),
});

type ChangeEmailForm = z.infer<typeof changeEmailSchema>;

const resetPasswordSchema = z
  .object({
    token: z.string().trim().min(4, 'Enter the reset token from your email'),
    new_password: z.string().min(8, 'Password must be at least 8 characters'),
    confirm_password: z.string().min(8, 'Confirm your new password'),
  })
  .refine((vals) => vals.new_password === vals.confirm_password, {
    message: 'Passwords do not match',
    path: ['confirm_password'],
  });

type ResetPasswordForm = z.infer<typeof resetPasswordSchema>;

export interface AccountSecurityModalProps {
  open: boolean;
  onClose: () => void;
  initialTab?: 'email' | 'password';
}

export const AccountSecurityModal: React.FC<AccountSecurityModalProps> = ({
  open,
  onClose,
  initialTab = 'email',
}) => {
  const { user, changeEmail, forgotPassword, resetPassword, updateDepartmentEmailLocal } =
    useAuthStore();
  const [tab, setTab] = useState<'email' | 'password'>(initialTab);
  const [syncDeptDirectory, setSyncDeptDirectory] = useState(true);
  const [emailStatusMsg, setEmailStatusMsg] = useState<string | null>(null);
  const [resetRequestedMsg, setResetRequestedMsg] = useState<string | null>(null);
  const [resetSuccessMsg, setResetSuccessMsg] = useState<string | null>(null);
  const [isSendingReset, setIsSendingReset] = useState(false);

  const trTitle = useTr('Account security');
  const trChangeEmail = useTr('Change Email');
  const trResetPassword = useTr('Reset Password');
  const trNewEmail = useTr('New email address');
  const trCurrPass = useTr('Current password');
  const trUpdateEmailBtn = useTr('Update email & send verification');
  const trSendReset = useTr('Send reset email');
  const trResetToken = useTr('Reset token / verification code');
  const trNewPass = useTr('New password');
  const trConfirmPass = useTr('Confirm new password');
  const trConfirmReset = useTr('Confirm password reset');

  useEffect(() => {
    if (open) {
      setTab(initialTab);
      setEmailStatusMsg(null);
      setResetRequestedMsg(null);
      setResetSuccessMsg(null);
    }
  }, [open, initialTab]);

  const emailForm = useForm<ChangeEmailForm>({
    resolver: zodResolver(changeEmailSchema),
    defaultValues: { new_email: '', current_password: '' },
  });

  const passwordForm = useForm<ResetPasswordForm>({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: { token: '', new_password: '', confirm_password: '' },
  });

  const onSubmitEmail = async (values: ChangeEmailForm) => {
    setEmailStatusMsg(null);
    try {
      const res = await changeEmail({
        new_email: values.new_email,
        current_password: values.current_password,
      });

      let deptNotice = '';
      if (user?.role === 'department' && user.department_id && syncDeptDirectory) {
        try {
          const deptRes = await updateDepartmentEmail(user.department_id, values.new_email);
          updateDepartmentEmailLocal(deptRes.contact_email);
          deptNotice = ` ${deptRes.message}`;
        } catch (deptErr) {
          toast.warning(getApiErrorMessage(deptErr, 'Account email changed, directory sync pending'));
        }
      }

      const finalMsg = `${res.message}${deptNotice}`.trim();
      setEmailStatusMsg(finalMsg);
      toast.success('Email update saved and Brevo verification triggered');
      emailForm.reset();
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to update email');
      toast.error(msg);
      emailForm.setError('new_email', { message: msg });
    }
  };

  const handleTriggerPasswordResetEmail = async () => {
    if (!user?.email) return;
    setIsSendingReset(true);
    setResetRequestedMsg(null);
    setResetSuccessMsg(null);
    try {
      const res = await forgotPassword(user.email);
      setResetRequestedMsg(
        res.message || `Password reset verification email sent via Brevo to ${user.email}`,
      );
      if (res.dev_reset_token) {
        passwordForm.setValue('token', res.dev_reset_token);
      }
      toast.success(`Reset email sent to ${user.email}`);
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Unable to send reset email'));
    } finally {
      setIsSendingReset(false);
    }
  };

  const onSubmitResetPassword = async (values: ResetPasswordForm) => {
    setResetSuccessMsg(null);
    try {
      const res = await resetPassword({
        email: user?.email,
        token: values.token,
        new_password: values.new_password,
      });
      setResetSuccessMsg(res.message);
      toast.success(res.message);
      passwordForm.reset();
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Unable to reset password');
      toast.error(msg);
      passwordForm.setError('token', { message: msg });
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={trTitle}
      subtitle={user ? `${user.name} · ${user.email}` : undefined}
    >
      <div className="flex flex-col gap-5">
        <div
          className="grid grid-cols-2 p-1 rounded-[12px]"
          style={{
            backgroundColor: 'var(--surface-alt)',
            border: '1px solid var(--border)',
          }}
          role="tablist"
        >
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'email'}
            onClick={() => setTab('email')}
            style={{
              backgroundColor: tab === 'email' ? 'var(--surface)' : 'transparent',
              color: tab === 'email' ? 'var(--primary-text)' : 'var(--text-muted)',
            }}
            className="h-9 rounded-[8px] text-[13px] font-semibold inline-flex items-center justify-center gap-2 transition-colors duration-120 cursor-pointer"
          >
            <Mail className="w-4 h-4" strokeWidth={1.75} />
            <span>{trChangeEmail}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'password'}
            onClick={() => setTab('password')}
            style={{
              backgroundColor: tab === 'password' ? 'var(--surface)' : 'transparent',
              color: tab === 'password' ? 'var(--primary-text)' : 'var(--text-muted)',
            }}
            className="h-9 rounded-[8px] text-[13px] font-semibold inline-flex items-center justify-center gap-2 transition-colors duration-120 cursor-pointer"
          >
            <KeyRound className="w-4 h-4" strokeWidth={1.75} />
            <span>{trResetPassword}</span>
          </button>
        </div>

        {tab === 'email' ? (
          <form onSubmit={emailForm.handleSubmit(onSubmitEmail)} className="flex flex-col gap-4">
            <div
              className="rounded-[12px] p-3 text-[13px]"
              style={{
                backgroundColor: 'var(--surface-alt)',
                border: '1px solid var(--border)',
                color: 'var(--text-muted)',
              }}
            >
              <div>
                Current email:{' '}
                <span className="font-semibold" style={{ color: 'var(--text)' }}>
                  {user?.email || 'Not set'}
                </span>
              </div>
              {user?.department_id ? (
                <div className="mt-1 font-mono-code text-[12px]">
                  Department ID: {user.department_id}
                </div>
              ) : null}
            </div>

            <Input
              label={trNewEmail}
              type="email"
              placeholder="officer.department@example.org"
              error={emailForm.formState.errors.new_email?.message}
              {...emailForm.register('new_email')}
            />

            <Input
              label={trCurrPass}
              type="password"
              placeholder="Enter current password"
              error={emailForm.formState.errors.current_password?.message}
              {...emailForm.register('current_password')}
            />

            {user?.role === 'department' && user.department_id ? (
              <label className="flex items-start gap-2.5 text-[13px] cursor-pointer">
                <input
                  type="checkbox"
                  checked={syncDeptDirectory}
                  onChange={(e) => setSyncDeptDirectory(e.target.checked)}
                  className="mt-0.5 w-4 h-4 accent-[var(--primary)]"
                />
                <span style={{ color: 'var(--text-muted)' }}>
                  Sync department directory routing email ({user.department_id}) and send Brevo
                  verification email
                </span>
              </label>
            ) : null}

            {emailStatusMsg ? (
              <div
                className="flex items-start gap-2 rounded-[12px] p-3 text-[13px]"
                style={{ backgroundColor: 'var(--success-bg)', color: 'var(--success)' }}
              >
                <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} />
                <span>{emailStatusMsg}</span>
              </div>
            ) : null}

            <div className="flex items-center justify-end gap-2 pt-2">
              <Button variant="secondary" onClick={onClose}>
                <Tr text="Cancel" />
              </Button>
              <Button
                type="submit"
                variant="primary"
                loading={emailForm.formState.isSubmitting}
                icon={<Mail className="w-4 h-4" strokeWidth={1.75} />}
              >
                {trUpdateEmailBtn}
              </Button>
            </div>
          </form>
        ) : (
          <div className="flex flex-col gap-4">
            <div
              className="rounded-[12px] p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              style={{
                backgroundColor: 'var(--surface-alt)',
                border: '1px solid var(--border)',
              }}
            >
              <div className="text-[13px]">
                <div className="font-semibold" style={{ color: 'var(--text)' }}>
                  <Tr text="Brevo email verification" />
                </div>
                <div style={{ color: 'var(--text-muted)' }}>
                  <Tr text="Dispatch a one-time reset token to" /> {user?.email}
                </div>
              </div>
              <Button
                size="sm"
                variant="secondary"
                loading={isSendingReset}
                onClick={handleTriggerPasswordResetEmail}
                icon={<Send className="w-3.5 h-3.5" strokeWidth={1.75} />}
              >
                {trSendReset}
              </Button>
            </div>

            {resetRequestedMsg ? (
              <div
                className="rounded-[12px] p-3 text-[13px]"
                style={{ backgroundColor: 'var(--info-bg)', color: 'var(--info)' }}
              >
                {resetRequestedMsg}
              </div>
            ) : null}

            <form
              onSubmit={passwordForm.handleSubmit(onSubmitResetPassword)}
              className="flex flex-col gap-4"
            >
              <Input
                label={trResetToken}
                placeholder="Paste reset code from Brevo email"
                error={passwordForm.formState.errors.token?.message}
                {...passwordForm.register('token')}
              />
              <Input
                label={trNewPass}
                type="password"
                placeholder="Minimum 8 characters"
                error={passwordForm.formState.errors.new_password?.message}
                {...passwordForm.register('new_password')}
              />
              <Input
                label={trConfirmPass}
                type="password"
                placeholder="Re-enter new password"
                error={passwordForm.formState.errors.confirm_password?.message}
                {...passwordForm.register('confirm_password')}
              />

              {resetSuccessMsg ? (
                <div
                  className="flex items-start gap-2 rounded-[12px] p-3 text-[13px]"
                  style={{ backgroundColor: 'var(--success-bg)', color: 'var(--success)' }}
                >
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" strokeWidth={1.75} />
                  <span>{resetSuccessMsg}</span>
                </div>
              ) : null}

              <div className="flex items-center justify-end gap-2 pt-2">
                <Button variant="secondary" onClick={onClose}>
                  <Tr text="Close" />
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  loading={passwordForm.formState.isSubmitting}
                  icon={<KeyRound className="w-4 h-4" strokeWidth={1.75} />}
                >
                  {trConfirmReset}
                </Button>
              </div>
            </form>
          </div>
        )}
      </div>
    </Modal>
  );
};
