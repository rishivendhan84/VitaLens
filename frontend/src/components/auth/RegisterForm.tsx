import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { isAxiosError } from 'axios';
import { GlassCard } from '../ui/GlassCard';
import { GradientButton } from '../ui/GradientButton';
import { AnimatedInput } from '../ui/AnimatedInput';
import { useAuth } from '../../hooks/useAuth';

function extractErrorMessage(error: unknown): string {
  if (isAxiosError(error)) {
    const data = error.response?.data as { detail?: string } | undefined;
    if (data?.detail) {
      return data.detail;
    }
    return 'Unable to create your account. Please try again.';
  }
  return 'An unexpected error occurred. Please try again.';
}

export function RegisterForm() {
  const navigate = useNavigate();
  const { register } = useAuth();

  const [email, setEmail] = useState<string>('');
  const [fullName, setFullName] = useState<string>('');
  const [password, setPassword] = useState<string>('');
  const [dataProcessingOptIn, setDataProcessingOptIn] = useState<boolean>(false);
  const [modelTrainingOptIn, setModelTrainingOptIn] = useState<boolean>(false);
  const [error, setError] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setError('');

    if (!dataProcessingOptIn) {
      setError('You must agree to data processing to create an account.');
      return;
    }

    setIsSubmitting(true);

    try {
      await register({
        email,
        password,
        full_name: fullName.trim() ? fullName.trim() : undefined,
        data_processing_opt_in: dataProcessingOptIn,
        model_training_opt_in: modelTrainingOptIn,
      });
      navigate('/');
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <GlassCard className="w-full max-w-md">
      <h1 className="mb-1 text-2xl font-bold text-gray-800">Create your account</h1>
      <p className="mb-6 text-sm text-gray-600">Start tracking your nutrition with VitaLens.</p>

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <AnimatedInput
          id="full_name"
          type="text"
          label="Full name (optional)"
          autoComplete="name"
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
        />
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
          autoComplete="new-password"
          required
          minLength={8}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />

        <fieldset className="space-y-3 rounded-xl border border-white/30 bg-white/30 p-4">
          <legend className="px-1 text-sm font-semibold text-gray-700">Consent</legend>

          <label className="flex items-start gap-3 text-sm text-gray-700">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 shrink-0 accent-purple-500"
              checked={dataProcessingOptIn}
              onChange={(e) => setDataProcessingOptIn(e.target.checked)}
              required
            />
            <span>
              I consent to VitaLens processing my data to analyse my meals and provide
              nutrition insights. <span className="text-red-500">(required)</span>
            </span>
          </label>

          <label className="flex items-start gap-3 text-sm text-gray-700">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 shrink-0 accent-purple-500"
              checked={modelTrainingOptIn}
              onChange={(e) => setModelTrainingOptIn(e.target.checked)}
            />
            <span>
              I agree to let VitaLens use my anonymised data to improve its models.{' '}
              <span className="text-gray-400">(optional)</span>
            </span>
          </label>
        </fieldset>

        {error && (
          <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600" role="alert">
            {error}
          </p>
        )}

        <GradientButton type="submit" disabled={isSubmitting} className="w-full">
          {isSubmitting ? 'Creating account…' : 'Create account'}
        </GradientButton>
      </form>

      <p className="mt-6 text-center text-sm text-gray-600">
        Already have an account?{' '}
        <Link to="/login" className="font-semibold text-purple-600 hover:text-purple-700">
          Sign in
        </Link>
      </p>
    </GlassCard>
  );
}
