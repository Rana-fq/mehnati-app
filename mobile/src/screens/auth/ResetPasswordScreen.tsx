import React, { useState } from 'react';
import { View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api, ApiError } from '../../api/client';
import { colors, space } from '../../theme';
import { Button, T } from '../../ui';
import { AuthLayout, FormError, IconField } from './AuthLayout';

/** Opened from a reset link: /reset-password/<uid>/<token> */
export default function ResetPasswordScreen({ route, navigation }: any) {
  const uid: string = route.params?.uid ?? '';
  const token: string = route.params?.token ?? '';
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const toLogin = () => navigation.reset({ index: 1, routes: [{ name: 'Main' }, { name: 'Login' }] });
  const toForgot = () => navigation.replace('ForgotPassword');

  const submit = async () => {
    setError(null);
    if (password.length < 8) return setError('كلمة المرور يجب أن تكون 8 أحرف على الأقل.');
    if (password !== confirm) return setError('كلمتا المرور غير متطابقتين.');
    setBusy(true);
    try {
      await api('/auth/password-reset/confirm/', { method: 'POST', body: { uid, token, new_password: password } });
      setDone(true);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'تعذر تعيين كلمة المرور');
    } finally {
      setBusy(false);
    }
  };

  if (!uid || !token) {
    return (
      <AuthLayout title="الرابط غير مكتمل" subtitle="افتح الرابط كما وصلك كاملًا، أو اطلب رابطًا جديدًا." onBack={toLogin}>
        <Button title="طلب رابط جديد" icon="key-outline" onPress={toForgot} />
      </AuthLayout>
    );
  }

  if (done) {
    return (
      <AuthLayout title="تم تغيير كلمة المرور" subtitle="سجّل الدخول الآن بكلمة المرور الجديدة." onBack={toLogin}>
        <View style={{ alignItems: 'center', gap: space.md }}>
          <View style={{ width: 64, height: 64, borderRadius: 32, backgroundColor: colors.successSoft, alignItems: 'center', justifyContent: 'center' }}>
            <Ionicons name="checkmark-circle" size={40} color={colors.success} />
          </View>
          <T center color={colors.muted}>للأمان، سُجّل خروجك من الأجهزة الأخرى التي كانت تستخدم كلمة المرور القديمة.</T>
        </View>
        <Button title="تسجيل الدخول" icon="log-in-outline" onPress={toLogin} />
      </AuthLayout>
    );
  }

  const linkProblem = !!error && /الرابط|الاستعادة/.test(error);
  return (
    <AuthLayout title="كلمة مرور جديدة" subtitle="اختر كلمة مرور قوية لا تقل عن 8 أحرف." onBack={toLogin}>
      <IconField
        label="كلمة المرور الجديدة" icon="lock-closed-outline" secure value={password} onChangeText={setPassword}
        placeholder="••••••••" autoComplete="new-password" textContentType="newPassword" returnKeyType="next"
        error={!!error && password.length < 8}
      />
      <IconField
        label="تأكيد كلمة المرور" icon="lock-closed-outline" secure value={confirm} onChangeText={setConfirm}
        placeholder="••••••••" autoComplete="new-password" textContentType="newPassword" returnKeyType="go" onSubmitEditing={submit}
        error={!!error && confirm !== password}
      />
      {error ? <FormError message={error} /> : null}
      <Button title="حفظ كلمة المرور" icon="checkmark-outline" loading={busy} onPress={submit} />
      {linkProblem ? <Button title="طلب رابط جديد" variant="outline" icon="key-outline" onPress={toForgot} /> : null}
    </AuthLayout>
  );
}
