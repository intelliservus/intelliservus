import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';

export function RunsPage() {
  const navigate = useNavigate();
  const [runId, setRunId] = useState('');

  return (
    <section className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold tracking-tight">运行</h1>
        <p className="text-sm text-muted-foreground">
          按 Run ID 查看运行详情、全链路 Trace 或取消在途运行。
        </p>
      </header>

      <Card>
        <CardHeader>
          <CardTitle>查询 Run</CardTitle>
          <CardDescription>后端暂未提供 Run 列表，请粘贴 Run ID。</CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="flex flex-col gap-2 sm:flex-row"
            onSubmit={(event) => {
              event.preventDefault();
              if (runId.trim()) {
                navigate(`/runs/${runId.trim()}`);
              }
            }}
          >
            <input
              aria-label="Run ID"
              className="h-9 flex-1 rounded-md border bg-background px-3 font-mono text-sm"
              value={runId}
              onChange={(event) => setRunId(event.target.value)}
              placeholder="00000000-0000-0000-0000-000000000000"
            />
            <Button type="submit" disabled={!runId.trim()}>
              查看运行
            </Button>
          </form>
        </CardContent>
      </Card>
    </section>
  );
}
