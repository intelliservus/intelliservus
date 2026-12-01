import { useState } from 'react';
import { ApiError } from '@/api/errors';
import { useApi } from '@/api/api-context';
import { PageError, PageLoading } from '@/components/feedback/page-state';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import type { Agent } from '@/features/agents/agents-api';
import { useUpdateAgent } from '@/features/agents/agents-hooks';
import { useKnowledgeBases, useKnowledgeBaseVersions } from '@/features/knowledge/knowledge-hooks';
import type { Tool, ToolVersion } from '@/features/tools/tools-api';
import { useTools, useToolVersions } from '@/features/tools/tools-hooks';

export function AgentBindingCard({
  agent,
  agentId,
  canManage,
}: {
  agent: Agent;
  agentId: string;
  canManage: boolean;
}) {
  const api = useApi();
  const updateAgent = useUpdateAgent(api, agentId);
  const bases = useKnowledgeBases(api, agent.workspaceId);
  const tools = useTools(api, agent.workspaceId);
  const [kbId, setKbId] = useState('');
  const versions = useKnowledgeBaseVersions(api, kbId, canManage && Boolean(kbId));
  const [knowledgeVersionId, setKnowledgeVersionId] = useState(
    agent.draftSnapshot.knowledge_base_version_id ?? '',
  );
  const [selectedToolVersions, setSelectedToolVersions] = useState<string[]>(
    agent.draftSnapshot.tool_version_ids ?? [],
  );
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  return (
    <Card>
      <CardHeader>
        <CardTitle>知识库与工具绑定</CardTitle>
        <CardDescription>
          绑定只写入草稿；创建版本后才会进入不可变快照。
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {saved && (
          <p role="status" className="rounded-md border p-3 text-sm">
            绑定已保存
          </p>
        )}
        {error && <PageError message={error} />}

        <section className="space-y-2">
          <h3 className="text-base font-semibold">知识库版本</h3>
          <p className="text-sm text-muted-foreground">
            当前：{knowledgeVersionId || '未绑定'}
          </p>
          {canManage && (
            <div className="grid gap-3 md:grid-cols-2">
              <label className="space-y-1 text-sm">
                <span className="font-medium">知识库</span>
                <select
                  aria-label="绑定知识库"
                  className="h-9 w-full rounded-md border bg-background px-3"
                  value={kbId}
                  onChange={(event) => {
                    setKbId(event.target.value);
                    setKnowledgeVersionId('');
                  }}
                >
                  <option value="">请选择知识库</option>
                  {(bases.data ?? []).map((base) => (
                    <option key={base.id} value={base.id}>
                      {base.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1 text-sm">
                <span className="font-medium">发布版本</span>
                <select
                  aria-label="绑定知识库版本"
                  className="h-9 w-full rounded-md border bg-background px-3"
                  value={knowledgeVersionId}
                  disabled={!kbId}
                  onChange={(event) => setKnowledgeVersionId(event.target.value)}
                >
                  <option value="">不绑定</option>
                  {(versions.data ?? []).map((version) => (
                    <option key={version.id} value={version.id}>
                      v{version.versionNo} · {new Date(version.publishedAt).toLocaleString()}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}
          {canManage && versions.isError && (
            <p role="alert" className="text-sm text-destructive">
              知识库版本加载失败
            </p>
          )}
        </section>

        <section className="space-y-2">
          <h3 className="text-base font-semibold">工具版本</h3>
          {!canManage ? (
            selectedToolVersions.length === 0 ? (
              <p className="text-sm text-muted-foreground">未绑定工具版本。</p>
            ) : (
              <ul className="space-y-1 text-sm">
                {selectedToolVersions.map((id) => (
                  <li key={id} className="font-mono text-xs">
                    {id}
                  </li>
                ))}
              </ul>
            )
          ) : tools.isPending ? (
            <PageLoading message="正在加载工具版本…" />
          ) : tools.isError ? (
            <PageError message="工具版本加载失败" />
          ) : (tools.data ?? []).length === 0 ? (
            <p className="text-sm text-muted-foreground">当前工作空间没有工具版本。</p>
          ) : (
            <div className="space-y-3">
              {(tools.data ?? []).map((tool) => (
                <ToolVersionGroup
                  key={tool.id}
                  tool={tool}
                  canManage={canManage}
                  selected={selectedToolVersions}
                  onToggle={(versionId, checked) =>
                    setSelectedToolVersions((current) =>
                      checked
                        ? [...current, versionId]
                        : current.filter((id) => id !== versionId),
                    )
                  }
                />
              ))}
            </div>
          )}
        </section>

        {canManage && (
          <Button
            disabled={updateAgent.isPending}
            onClick={() => {
              setError(null);
              setSaved(false);
              void updateAgent
                .mutateAsync({
                  knowledge_base_version_id: knowledgeVersionId || null,
                  tool_version_ids: selectedToolVersions,
                })
                .then(
                  () => setSaved(true),
                  (err: unknown) =>
                    setError(err instanceof ApiError ? err.message : '保存绑定失败'),
                );
            }}
          >
            {updateAgent.isPending ? '保存中…' : '保存绑定'}
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

function ToolVersionGroup({
  tool,
  canManage,
  selected,
  onToggle,
}: {
  tool: Tool;
  canManage: boolean;
  selected: string[];
  onToggle: (versionId: string, checked: boolean) => void;
}) {
  const api = useApi();
  const versions = useToolVersions(api, tool.id, canManage);

  if (!canManage) {
    return null;
  }
  if (versions.isPending) {
    return <PageLoading message="正在加载工具版本…" />;
  }
  if (versions.isError) {
    return <PageError message="工具版本加载失败" />;
  }
  if (!versions.data?.length) {
    return (
      <p className="text-sm text-muted-foreground">
        {tool.name} 暂无版本。
      </p>
    );
  }

  return (
    <div className="space-y-2">
      {versions.data.map((version) => (
        <ToolVersionRow
          key={version.id}
          version={version}
          toolName={tool.name}
          checked={selected.includes(version.id)}
          disabled={!canManage}
          onToggle={(checked) => onToggle(version.id, checked)}
        />
      ))}
    </div>
  );
}

function ToolVersionRow({
  toolName,
  version,
  checked,
  disabled,
  onToggle,
}: {
  toolName: string;
  version: ToolVersion;
  checked: boolean;
  disabled: boolean;
  onToggle: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-2 rounded-md border p-2 text-sm">
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onToggle(event.target.checked)}
      />
      <span className="font-medium">{toolName}</span>
      <span className="text-muted-foreground">v{version.versionNo}</span>
      <Badge variant="outline">{version.riskLevel}</Badge>
    </label>
  );
}
