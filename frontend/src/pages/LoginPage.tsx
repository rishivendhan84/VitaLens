import { PageWrapper } from '../components/layout/PageWrapper';
import { MeshBackground } from '../components/layout/MeshBackground';
import { LoginForm } from '../components/auth/LoginForm';

export function LoginPage() {
  return (
    <PageWrapper>
      <MeshBackground />
      <div className="flex min-h-screen items-center justify-center p-6">
        <LoginForm />
      </div>
    </PageWrapper>
  );
}

export default LoginPage;
