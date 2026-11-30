import { Link, useNavigate, useParams } from 'react-router';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { PageError, PageLoading } from '@/components/feedback/page-state';
import { NameForm } from '@/components/form/name-form';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  useUpdateWorkspace,
  useWorkspace,
} from '@/features/workspaces/workspaces-hooks';

export function WorkspaceDetailPage() {
  const api = useApi();
  const navigate = useNavigate();
  const { workspaceId = '' } = useParams();
  const workspace = useWorkspace(api, workspaceId);
  const updateWorkspace = useUpdateWorkspace(api);

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <Link className="text-sm text-muted-foreground hover:underline" to="/workspaces">
          返回工作空间列表
        </Link>
        <h1 className="text-xl font-semibold tracking-tight">工作空间详情</h1>
      </header>

      {workspace.isPending ? (
        <PageLoading message="正在加载工作空间…" />
      ) : workspace.isError ? (
        <PageError
          message={
            workspace.error instanceof ApiError ? workspace.error.message : '工作空间加载失败'
          }
          onRetry={() => void workspace.refetch()}
        />
      ) : (
        <Card>
          <CardHeader>
            <CardTitle>{workspace.data.name}</CardTitle>
            <CardDescription>修改工作空间名称，或管理成员。</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <NameForm
              label="工作空间名称"
              submitLabel="保存"
              defaultName={workspace.data.name}
              onSubmit={async (name) => {
                await updateWorkspace.mutateAsync({
                  id: workspace.data.id,
                  input: { name },
                });
              }}
              onSuccess={() => navigate('/workspaces')}
            />
            <Button variant="outline" asChild>
              <Link to={`/workspaces/${workspace.data.id}/members`}>管理成员</Link>
            </Button>
          </CardContent>
        </Card>
      )}
    </section>
  );
}
