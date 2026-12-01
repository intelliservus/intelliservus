import type { SVGProps } from 'react';

const PATHS: Record<string, string[]> = {
  overview: ['M4 4h6v6H4z', 'M14 4h6v6h-6z', 'M4 14h6v6H4z', 'M14 14h6v6h-6z'],
  queues: ['M4 6h16', 'M4 12h16', 'M4 18h10', 'M18 18h2'],
  tenants: ['M4 20V8l8-4 8 4v12', 'M9 20v-6h6v6', 'M8 10h.01', 'M16 10h.01'],
  workspaces: ['M12 3 3 8l9 5 9-5-9-5z', 'M3 13l9 5 9-5', 'M3 18l9 5 9-5'],
  channels: ['M9 7V4', 'M15 7V4', 'M7 7h10v4a5 5 0 0 1-10 0z', 'M12 16v4'],
  agents: ['M12 3v3', 'M6 9h12v8H6z', 'M9 13h.01', 'M15 13h.01', 'M9 20v-3', 'M15 20v-3'],
  identity: ['M12 3 4 6v6c0 4 3.5 7.5 8 9 4.5-1.5 8-5 8-9V6l-8-3z', 'M9 12l2 2 4-4'],
  collaboration: ['M8 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M16 13a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M2 20c0-3 2.5-5 6-5s6 2 6 5', 'M14 15c3 0 5 1.8 5 5'],
  knowledge: ['M4 5a2 2 0 0 1 2-2h12v18H6a2 2 0 0 1-2-2z', 'M8 7h6', 'M8 11h6'],
  tools: ['M14 6a4 4 0 0 1 5 5l-9 9-5 1 1-5 8-8z', 'M13 7l4 4'],
  models: ['M7 7h10v10H7z', 'M9 3v4', 'M15 3v4', 'M9 17v4', 'M15 17v4', 'M3 9h4', 'M3 15h4', 'M17 9h4', 'M17 15h4'],
  evaluation: ['M4 4h16v16H4z', 'M8 12l3 3 5-6'],
  analytics: ['M4 20V10', 'M10 20V4', 'M16 20v-7', 'M22 20H2'],
  audit: ['M6 3h9l4 4v14H6z', 'M14 3v5h5', 'M9 13h6', 'M9 17h6'],
};

export function ModuleIcon({
  path,
  className,
  ...props
}: { path: string } & SVGProps<SVGSVGElement>) {
  const paths = PATHS[path] ?? ['M4 4h16v16H4z'];
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
      {...props}
    >
      {paths.map((d) => (
        <path key={d} d={d} />
      ))}
    </svg>
  );
}
