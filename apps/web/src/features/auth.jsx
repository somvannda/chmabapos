import { useEffect, useRef, useState } from "react";
import { AlertTriangle, ArrowLeft, ArrowRight, Check, CheckCircle2, Eye, EyeOff, LockKeyhole, Mail, ShieldCheck, Sparkles } from "lucide-react";
import { Logo, ThemeToggle, Badge, Field, Button } from "../components/ui";
import { GoogleSignInButton } from "./googleSignIn";
import { TurnstileWidget, TURNSTILE_SITE_KEY } from "../lib/turnstile";
import { analytics, authFailureReason, safeTrack } from "../lib/analytics";

function AuthPage({ mode, setMode, stage, setStage, email, setEmail, onContinue, onVerify, onForgotPassword, onResend, onBack, error, loading }) {  const isSignup = mode === "signup";
const [fullName, setFullName] = useState("");
const [password, setPassword] = useState("");
const [showPassword, setShowPassword] = useState(false);
const [rememberMe, setRememberMe] = useState(false);  const [resending, setResending] = useState(false);  const [turnstileToken, setTurnstileToken] = useState("");  // Which submit produced the current error, so a failure is attributed to the
  // action the merchant actually took. The error text itself is never sent.
  const attempt = useRef("");  useEffect(() => { if (isSignup) safeTrack(analytics, "auth.signup_started", { mode: "signup" }); }, [isSignup]);  useEffect(() => {    if (!error || !attempt.current) return;    const action = attempt.current;    attempt.current = "";    safeTrack(analytics, action === "signup" ? "auth.signup_failed" : "auth.login_failed", { reason: authFailureReason(error) });  }, [error]);  return <div className="min-h-[100dvh] bg-[#f7f7fa] p-4 sm:p-6"><div className="mx-auto flex min-h-[calc(100dvh-2rem)] max-w-[1180px] overflow-hidden rounded-[28px] border border-[#e7e6ef] bg-white shadow-panel sm:min-h-[calc(100dvh-3rem)]"><div className="mesh-bg relative hidden w-[43%] overflow-hidden p-10 text-white lg:flex lg:flex-col"><div className="absolute -right-24 top-24 h-72 w-72 rounded-full border-[38px] border-[#6957f5]/25" /><div className="absolute -bottom-32 -left-20 h-80 w-80 rounded-full bg-[#c4f27c]/10 blur-2xl" /><Logo light /><div className="relative z-10 mt-auto"><div className="mb-7 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#c4f27c] text-[#17181c]"><Sparkles size={21} /></div><h1 className="max-w-[390px] text-4xl font-extrabold leading-[1.07] tracking-[-.06em]">A clearer way<br />to run your day.</h1><p className="mt-5 max-w-[330px] text-sm leading-6 text-[#a9aab2]">One home for every sale, every item, and every small win.</p><div className="mt-10 space-y-4">{["Set up your store in under 5 minutes", "Built-in KHQR and local payments", "Know your stock before it runs out"].map((item) => <div key={item} className="flex items-center gap-3 text-xs text-[#d3d3d7]"><span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#303139] text-[#c4f27c]"><Check size={12} /></span>{item}</div>)}</div></div><p className="relative z-10 mt-12 text-[11px] text-[#6f7078]">Trusted by independent stores across Southeast Asia</p></div><div className="flex flex-1 flex-col"><div className="flex items-center justify-end p-6 sm:p-10"><div className="flex items-center gap-3"><ThemeToggle /><span className="text-xs text-[#92939d]">{isSignup ? "Already have an account?" : "New to Chmaba?"} <button onClick={() => { setMode(isSignup ? "signin" : "signup"); setStage("form"); }} className="font-bold text-[#6957f5]">{isSignup ? "Sign in" : "Create account"}</button></span></div></div><div className="mx-auto flex w-full max-w-[410px] flex-1 flex-col justify-center px-6 pb-12 sm:px-10"><button onClick={onBack} className="mb-8 flex w-fit items-center gap-2 text-xs font-semibold text-[#92939d] hover:text-[#25262d]"><ArrowLeft size={14} /> Back to home</button>{stage === "confirm" ? <Confirmation email={email} onContinue={onVerify} onResend={onResend} loading={loading} error={error} setStage={setStage} /> : <><div><Badge tone="violet">{isSignup ? "GET STARTED" : "WELCOME BACK"}</Badge><h2 className="mt-4 text-3xl font-extrabold tracking-[-.055em] text-[#202128]">{isSignup ? "Create your workspace" : "Welcome back"}</h2><p className="mt-2 text-sm leading-6 text-[#898a95]">{isSignup ? "Start with the basics. You can change everything later." : "Sign in to pick up where you left off."}</p></div><form className="mt-8 space-y-4" onSubmit={(event) => { event.preventDefault(); attempt.current = isSignup ? "signup" : "login"; safeTrack(analytics, isSignup ? "auth.signup_submitted" : "auth.login_submitted", isSignup ? { mode: "signup", turnstile: Boolean(turnstileToken) } : { method: "password" }); onContinue({ email, password, fullName, rememberMe, mode, turnstileToken }); }}>        {isSignup && <Field label="Your name" required placeholder="e.g. Nadia Sok" value={fullName} onChange={(event) => setFullName(event.target.value)} />}        <Field label="Work email" type="email" required placeholder="you@yourstore.com" value={email} onChange={(event) => setEmail(event.target.value)} />        <label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Password</span><div className="relative"><input className="h-11 w-full rounded-xl border border-[#dfdfe8] bg-white px-3.5 pr-10 text-sm outline-none transition placeholder:text-[#aaabb4] focus:border-[#887bf3] focus:ring-4 focus:ring-[#6957f5]/10" type={showPassword ? "text" : "password"} required minLength={8} placeholder="At least 8 characters" value={password} onChange={(event) => setPassword(event.target.value)} /><button type="button" onClick={() => setShowPassword((visible) => !visible)} aria-label={showPassword ? "Hide password" : "Show password"} className="absolute right-2.5 top-2.5 flex h-6 w-6 items-center justify-center rounded-md text-[#b0b1ba] transition hover:bg-[#f2f2f6] hover:text-[#6957f5]">{showPassword ? <EyeOff size={15} /> : <Eye size={15} />}</button></div></label>        {!isSignup && <div className="flex items-center justify-between"><label className="flex cursor-pointer select-none items-center gap-2"><input type="checkbox" checked={rememberMe} onChange={(event) => setRememberMe(event.target.checked)} className="h-4 w-4 accent-[#6957f5]" /><span className="text-xs font-medium text-[#6f7078]">Remember me for 30 days</span></label><button type="button" onClick={onForgotPassword} className="text-xs font-semibold text-[#6957f5]">Forgot password?</button></div>}        {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs font-medium leading-5 text-[#c2564b]">{error}</p>}        {!isSignup && /confirm your email/i.test(error || "") && <button type="button" onClick={async () => { if (resending) return; setResending(true); try { await onResend(); } finally { setResending(false); } }} disabled={resending || loading} className="w-full rounded-xl border border-[#e6e5f3] bg-[#faf9ff] px-3 py-2.5 text-xs font-bold text-[#6957f5] transition hover:bg-[#f1eeff] disabled:opacity-60">{resending ? "Sending a new code..." : "Resend confirmation email"}</button>}{TURNSTILE_SITE_KEY && <TurnstileWidget onToken={setTurnstileToken} resetSignal={error} />}        <Button className="mt-2 w-full" size="lg" type="submit" disabled={loading}>{loading ? "Working..." : isSignup ? "Continue with email" : "Sign in to Chmaba"}<ArrowRight size={15} /></Button></form><GoogleSignInButton remember={isSignup || rememberMe} /><p className="mt-7 text-center text-[11px] leading-5 text-[#a0a1aa]">By continuing, you agree to Chmaba's <span className="font-semibold text-[#6d6e78]">Terms</span> and <span className="font-semibold text-[#6d6e78]">Privacy Policy</span>.</p></>}</div></div></div></div>;}

function PasswordResetPage({ token, onSubmit, onBack, onRequestNew, error, loading, success, checking, invalid }) {  const [password, setPassword] = useState("");  const [confirmPassword, setConfirmPassword] = useState("");  const [showPassword, setShowPassword] = useState(false);  const [showConfirmPassword, setShowConfirmPassword] = useState(false);  const submit = (event) => {    event.preventDefault();    if (password !== confirmPassword) return onSubmit({ error: "Passwords do not match" });    onSubmit({ token, password });  };  return <div className="min-h-[100dvh] bg-[#f7f7fa] p-4 sm:p-6"><div className="mx-auto flex min-h-[calc(100dvh-2rem)] max-w-[980px] overflow-hidden rounded-[28px] border border-[#e7e6ef] bg-white shadow-panel sm:min-h-[calc(100dvh-3rem)]"><div className="mesh-bg relative hidden w-[44%] overflow-hidden p-10 text-white lg:flex lg:flex-col"><div className="absolute -right-24 top-20 h-72 w-72 rounded-full border-[38px] border-[#6957f5]/25" /><div className="absolute -bottom-32 -left-20 h-80 w-80 rounded-full bg-[#c4f27c]/10 blur-2xl" /><Logo light /><div className="relative z-10 mt-auto"><div className="mb-6 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#c4f27c] text-[#17181c]"><LockKeyhole size={21} /></div><h1 className="text-4xl font-extrabold leading-[1.06] tracking-[-.06em]">A fresh key<br />to your workspace.</h1><p className="mt-5 max-w-[320px] text-sm leading-6 text-[#a9aab2]">Reset your password securely, then get back to running your store.</p></div></div><div className="flex flex-1 flex-col"><div className="flex items-center justify-end p-6 sm:p-10"><ThemeToggle /></div><div className="mx-auto flex w-full max-w-[400px] flex-1 flex-col justify-center px-6 pb-12 sm:px-10">{invalid ? <div className="text-center"><div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-[#fff5f3] text-[#c2564b]"><AlertTriangle size={29} /></div><h2 className="mt-6 text-3xl font-extrabold tracking-[-.055em]">Reset link expired</h2><p className="mt-3 text-sm leading-6 text-[#898a95]">This link has already been used or has expired. Request a new one to set your password.</p><Button className="mt-7 w-full" size="lg" onClick={onRequestNew}>Request a new link <ArrowRight size={15} /></Button><button type="button" onClick={onBack} className="mt-4 text-xs font-semibold text-[#92939d] hover:text-[#25262d]">Back to sign in</button></div> : checking ? <div className="text-center"><div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-[#f4f3ff] text-[#6957f5]"><LockKeyhole size={29} /></div><p className="mt-6 text-sm font-medium text-[#898a95]">Checking your reset link...</p></div> : success ? <div className="text-center"><div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-[#eff9e5] text-[#65a53e]"><CheckCircle2 size={29} /></div><h2 className="mt-6 text-3xl font-extrabold tracking-[-.055em]">Password updated</h2><p className="mt-3 text-sm leading-6 text-[#898a95]">Your password is ready. Sign in with your new password.</p><Button className="mt-7 w-full" size="lg" onClick={onBack}>Go to sign in <ArrowRight size={15} /></Button></div> : <><Badge tone="violet">ACCOUNT RECOVERY</Badge><h2 className="mt-4 text-3xl font-extrabold tracking-[-.055em] text-[#202128]">Set a new password</h2><p className="mt-2 text-sm leading-6 text-[#898a95]">Choose a strong password with at least 8 characters.</p><form onSubmit={submit} className="mt-8 space-y-4"><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">New password</span><div className="relative"><input type={showPassword ? "text" : "password"} required minLength={8} value={password} onChange={(event) => setPassword(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 pr-10 text-sm outline-none focus:border-[#887bf3] focus:ring-4 focus:ring-[#6957f5]/10" placeholder="At least 8 characters" /><button type="button" onClick={() => setShowPassword((visible) => !visible)} aria-label={showPassword ? "Hide password" : "Show password"} className="absolute right-2.5 top-2.5 flex h-6 w-6 items-center justify-center rounded-md text-[#b0b1ba] transition hover:bg-[#f2f2f6] hover:text-[#6957f5]">{showPassword ? <EyeOff size={15} /> : <Eye size={15} />}</button></div></label><label className="block"><span className="mb-1.5 block text-xs font-semibold text-[#4f5059]">Confirm password</span><div className="relative"><input type={showConfirmPassword ? "text" : "password"} required minLength={8} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} className="h-11 w-full rounded-xl border border-[#dfdfe8] px-3.5 pr-10 text-sm outline-none focus:border-[#887bf3] focus:ring-4 focus:ring-[#6957f5]/10" placeholder="Repeat your password" /><button type="button" onClick={() => setShowConfirmPassword((visible) => !visible)} aria-label={showConfirmPassword ? "Hide password" : "Show password"} className="absolute right-2.5 top-2.5 flex h-6 w-6 items-center justify-center rounded-md text-[#b0b1ba] transition hover:bg-[#f2f2f6] hover:text-[#6957f5]">{showConfirmPassword ? <EyeOff size={15} /> : <Eye size={15} />}</button></div></label>{(error || (!token && "Reset link is missing")) && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-xs leading-5 text-[#c2564b]">{error || "Reset link is missing"}</p>}<Button className="w-full" size="lg" type="submit" disabled={loading || !token}>{loading ? "Updating..." : "Update password"} <Check size={15} /></Button></form></>}</div></div></div></div>;}

function AccessDeniedPage({ onBack, onSignOut, onSignInAsAdmin }) {  return <div className="flex min-h-screen items-center justify-center bg-[#fafafd] p-6"><div className="max-w-md rounded-2xl border border-[#e9e9ef] bg-white p-7 text-center shadow-soft"><div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#fff0ee] text-[#c2564b]"><LockKeyhole size={21} /></div><h1 className="mt-5 text-xl font-extrabold tracking-[-.04em]">Admin access required</h1><p className="mt-2 text-sm leading-6 text-[#898a95]">This is a merchant account. To open the Chmaba control room, sign in with a platform admin account. Your current merchant session will be signed out.</p><div className="mt-6 flex flex-col gap-2"><Button className="w-full" onClick={onSignInAsAdmin}><ShieldCheck size={15} /> Sign in as admin</Button><div className="flex gap-2"><Button variant="outline" className="flex-1" onClick={onBack}>Back to workspace</Button><Button variant="ghost" className="flex-1" onClick={onSignOut}>Sign out</Button></div></div></div></div>;}

function Confirmation({ email, onContinue, onResend, loading, error, setStage }) {
  const [digits, setDigits] = useState(() => Array(6).fill(""));
  const [resending, setResending] = useState(false);
  const refs = useRef([]);
  const attempted = useRef(false);
  useEffect(() => {
    if (!error || !attempted.current) return;
    attempted.current = false;
    const reason = authFailureReason(error);
    // "We sent a fresh code" is a notice thrown as an error, not a failure.
    if (reason !== "code_resent") safeTrack(analytics, "auth.verify_failed", { reason });
  }, [error]);
  const submit = (value) => {
    if (loading) return;
    const finalCode = (value || digits.join("")).trim();
    if (finalCode.length < 6) return;
    attempted.current = true;
    safeTrack(analytics, "auth.verify_submitted", { method: "code" });
    onContinue(finalCode);
  };
  const resend = async () => {
    if (resending) return;
    safeTrack(analytics, "auth.verify_resent", {});
    setResending(true);
    try {
      await onResend();
    } finally {
      setResending(false);
    }
  };
  const handleChange = (index, raw) => {
    if (loading) return;
    const character = raw.replace(/\D/g, "").slice(-1);
    const wasComplete = digits.every(Boolean);
    const next = [...digits];
    next[index] = character;
    setDigits(next);
    if (!character) return;
    if (index < 5) refs.current[index + 1]?.focus();
    const nowComplete = next.every(Boolean);
    if (nowComplete && !wasComplete) submit(next.join(""));
  };
  const handleKeyDown = (index, event) => {
    if (event.key === "Backspace") {
      event.preventDefault();
      if (digits[index]) {
        const next = [...digits];
        next[index] = "";
        setDigits(next);
      } else if (index > 0) {
        refs.current[index - 1]?.focus();
      }
    } else if (event.key === "ArrowLeft" && index > 0) {
      event.preventDefault();
      refs.current[index - 1]?.focus();
    } else if (event.key === "ArrowRight" && index < 5) {
      event.preventDefault();
      refs.current[index + 1]?.focus();
    }
  };
  const handlePaste = (event, index) => {
    if (loading) return;
    const pasted = (event.clipboardData?.getData("text") || "").replace(/\D/g, "").slice(0, 6);
    if (!pasted) return;
    event.preventDefault();
    const next = Array(6).fill("");
    pasted.split("").forEach((character, offset) => {
      const position = index + offset;
      if (position < 6) next[position] = character;
    });
    setDigits(next);
    refs.current[Math.min(index + pasted.length, 5)]?.focus();
    if (next.every(Boolean)) submit(next.join(""));
  };
  return (
    <div className="text-center">
      <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-2xl bg-[#eff9e5] text-[#65a53e]"><Mail size={27} /></div>
      <h2 className="mt-6 text-3xl font-extrabold tracking-[-.055em] text-[#202128]">Check your inbox</h2>
      <p className="mx-auto mt-3 max-w-[330px] text-sm leading-6 text-[#898a95]">We sent a 6-digit confirmation code to <strong className="text-[#383941]">{email || "your email"}</strong>. Enter it below to confirm your account.</p>
      <form onSubmit={(event) => { event.preventDefault(); submit(); }} className="mt-6 space-y-4">
        <div className="mx-auto grid w-full max-w-[340px] grid-cols-6 gap-2">
          {digits.map((digit, index) => (
            <input
              key={index}
              ref={(element) => { refs.current[index] = element; }}
              value={digit}
              onChange={(event) => handleChange(index, event.target.value)}
              onKeyDown={(event) => handleKeyDown(index, event)}
              onPaste={(event) => handlePaste(event, index)}
              onFocus={(event) => event.target.select()}
              inputMode="numeric"
              maxLength={1}
              autoFocus={index === 0}
              disabled={loading}
              aria-label={`Digit ${index + 1} of 6`}
              className="h-14 w-full min-w-0 rounded-xl border border-[#dfdfe8] bg-white px-0 text-center text-xl font-bold text-[#22232a] outline-none transition focus:border-[#887bf3] focus:ring-4 focus:ring-[#6957f5]/10 disabled:opacity-50"
            />
          ))}
        </div>
        {error && <p className="rounded-xl border border-[#ffd7d2] bg-[#fff5f3] px-3 py-2.5 text-left text-xs font-medium leading-5 text-[#c2564b]">{error}</p>}
        <Button type="submit" className="w-full" size="lg" disabled={loading}><span>{loading ? "Confirming..." : "Confirm email & continue"}</span> <ArrowRight size={15} /></Button>
      </form>
      <button type="button" onClick={resend} disabled={resending || loading} className="mt-4 text-xs font-semibold text-[#6957f5] hover:text-[#7b6bf7]">{resending ? "Sending..." : "Didn't get the code? Resend it"}</button>
      <button type="button" onClick={() => setStage("form")} className="mt-3 block w-full text-xs font-semibold text-[#898a95] hover:text-[#6957f5]">Use a different email</button>
    </div>
  );
}

export {
  AuthPage,
  PasswordResetPage,
  AccessDeniedPage,
  Confirmation,
};