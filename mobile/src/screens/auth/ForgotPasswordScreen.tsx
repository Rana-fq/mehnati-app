import React, { useState } from 'react';
import { Linking, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { api, ApiError } from '../../api/client';
import { colors, space } from '../../theme';
import { Button, T } from '../../ui';
import { AuthLayout, FormError, IconField, SwitchLink } from './AuthLayout';

type Sent = { channel: 'email' | 'whatsapp'; detail: string; whatsapp_url?: string };

/** «Forgot password»: the link arrives by email, or (when the server has no email) via the administrator on WhatsApp. */
export default function ForgotPasswordScreen({ navigation }: any) {
  const [email, setEmail] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState<Sent | null>(null);

  const leave = () => (navigation.canGoBack() ? navigation.goBack() : navigation.navigate('Login'));
  const openWhatsApp = (url: string) => Linking.openURL(url).catch(() => setError('تعذر فتح واتساب. تواصل مع الإدارة مباشرة.'));

  const submit = async () => {
    setError(null);
    if (!/^\S+@\S+\.\S+$/.test(email.trim())) return setError('اكتب البريد الإلكتروني الذي سجّلت به.');
    setBusy(true);
    try {
      const r = await api<Sent>('/auth/password-reset/', { method: 'POST', body: { email: email.trim() } });
      setSent(r);
      if (r.whatsapp_url) openWhatsApp(r.whatsapp_url);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'تعذر إرسال الطلب');
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    const byEmail = sent.channel === 'email';
    return (
      <AuthLayout title={byEmail ? 'تفقّد بريدك' : 'تم تسجيل طلبك'} subtitle={email.trim()} onBack={leave}>
        <View style={{ alignItems: 'center', gap: space.md }}>
          <View style={{ width: 64, height: 64, borderRadius: 32, backgroundColor: colors.successSoft, alignItems: 'center', justifyContent: 'center' }}>
            <Ionicons name={byEmail ? 'mail-open-outline' : 'logo-whatsapp'} size={34} color={colors.success} />
          </View>
          <T center color={colors.muted}>{sent.detail}</T>
          {!byEmail ? (
            <T center size={13} color={colors.muted}>
              فُتح واتساب برسالة جاهزة. اضغط «إرسال» فيه، وستردّ عليك الإدارة برابط تختار منه كلمة مرور جديدة.
            </T>
          ) : null}
        </View>
        {error ? <FormError message={error} /> : null}
        {sent.whatsapp_url ? <Button title="فتح واتساب وإرسال الطلب" icon="logo-whatsapp" onPress={() => openWhatsApp(sent.whatsapp_url!)} /> : null}
        <Button title="العودة لتسجيل الدخول" variant="outline" icon="log-in-outline" onPress={() => navigation.replace('Login')} />
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title="نسيت كلمة المرور؟" subtitle="اكتب بريدك الإلكتروني وسنرسل لك رابطًا لتعيين كلمة مرور جديدة." onBack={leave}>
      <IconField
        label="البريد الإلكتروني" icon="mail-outline" value={email} onChangeText={setEmail} placeholder="name@example.com"
        autoCapitalize="none" keyboardType="email-address" autoComplete="email" textContentType="emailAddress"
        returnKeyType="send" onSubmitEditing={submit} error={!!error}
      />
      {error ? <FormError message={error} /> : null}
      <Button title="إرسال رابط الاستعادة" icon="key-outline" loading={busy} onPress={submit} />
      <SwitchLink question="تذكّرت كلمة المرور؟" action="تسجيل الدخول" onPress={() => navigation.replace('Login')} />
    </AuthLayout>
  );
}
