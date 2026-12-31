import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { isAxiosError } from 'axios';
import { GlassCard } from '../ui/GlassCard';
import { GradientButton } from '../ui/GradientButton';
import { AnimatedInput } from '../ui/AnimatedInput';
import { useAuth } from '../../hooks/useAuth';

function extractErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const detail = error.response?.data as { detail?: string } | undefined;
    if (detail?.detail) {
      return detail.detail;
    }
    if (error.response?.status === 429) {
      return 'Too many sign-in attempts. Please wait a minute and try again.';
    }
    return error.response?.status === 401
      ? 'Invalid email or password.'
      : 'Unable to sign in. Please try again.';
  }
  return 'An unexpected error occurred. Please try again.';
}

export function LoginForm() {
  const navigate = useNavigate();
  const { login } = useAuth();

  const [email, setEmail] = useState<string>('');
  const [password, setPassword] = useState<string>('');
  const [error, setError] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setError('');
    setIsSubmitting(true);

    try {
      await login(email, password);
      navigate('/');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <GlassCard className="w-full max-w-md">
      <h1 className="mb-1 text-2xl font-bold text-gray-800">Welcome back</h1>
      <p className="mb-6 text-sm text-gray-600">Sign in to your VitaLens account.</p>

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <AnimatedInput
          id="email"
          type="email"
          label="Email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <AnimatedInput
          id="password"
          type="password"
          label="Password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />

        {error && (
          <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600" role="alert">
            {error}
          </p>
        )}

        <GradientButton type="submit" disabled={isSubmitting} className="w-full">
          {isSubmitting ? 'Signing in…' : 'Sign in'}
        </GradientButton>
      </form>

      <p className="mt-6 text-center text-sm text-gray-600">
        Don&apos;t have an account?{' '}
        <Link to="/register" className="font-semibold text-purple-600 hover:text-purple-700">
          Create one
        </Link>
      </p>
    </GlassCard>
  );
}
