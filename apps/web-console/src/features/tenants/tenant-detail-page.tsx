import { Link, useNavigate, useParams } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { PageError, PageLoading } from '@/components/feedback/page-state';
import { NameForm } from '@/components/form/name-form';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { useTenant, useUpdateTenant } from '@/features/tenants/tenants-hooks';

export function TenantDetailPage() {
  const api = useApi();
  const navigate = useNavigate();
  const { tenantId = '' } = useParams();
  const tenant = useTenant(api, tenantId);
  const updateTenant = useUpdateTenant(api);

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <Link className="text-sm text-muted-foreground hover:underline" to="/tenants">
          返回租户列表
        </Link>
        <h1 className="text-xl font-semibold tracking-tight">租户详情</h1>
      </header>

      {tenant.isPending ? (
        <PageLoading message="正在加载租户…" />
      ) : tenant.isError ? (
        <PageError
          message={tenant.error instanceof ApiError ? tenant.error.message : '租户加载失败'}
          onRetry={() => void tenant.refetch()}
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>{tenant.data.name}</CardTitle>
            <CardDescription>修改租户名称。</CardDescription>
          </CardHeader>
          <CardContent>
            <NameForm
              label="租户名称"
              submitLabel="保存"
              defaultName={tenant.data.name}
              onSubmit={async (name) => {
                await updateTenant.mutateAsync({ id: tenant.data.id, input: { name } });
              }}
              onSuccess={() => navigate('/tenants')}
            />
          </CardContent>
        </Card>
      )}
    </section>
  );
}
