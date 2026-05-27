import { CollapsibleSection } from '../components/ui/CollapsibleSection';
import { SystemHealthStrip } from '../components/panels/SystemHealthStrip';
import { KpiRow } from '../components/panels/KpiRow';
import { AttentionBar } from '../components/panels/AttentionBar';
import { EmergencyStopBanner } from '../components/panels/EmergencyStopBanner';
import { LiveSessionsCard } from '../components/panels/LiveSessionsCard';
import { TokenUsageCard } from '../components/panels/TokenUsageCard';
import { CacheEfficiencyCard } from '../components/panels/CacheEfficiencyCard';
import { SessionOutcomesCard } from '../components/panels/SessionOutcomesCard';
import { ToolLatencyCard } from '../components/panels/ToolLatencyCard';
import { HookActivityCard } from '../components/panels/HookActivityCard';
import { ProjectBreakdownCard } from '../components/panels/ProjectBreakdownCard';
import { AgentFanoutCard } from '../components/panels/AgentFanoutCard';
import { EditAcceptanceCard } from '../components/panels/EditAcceptanceCard';
import { ProductivityCard } from '../components/panels/ProductivityCard';
import { PressurePanel } from '../components/panels/PressurePanel';
import { DecisionsCard } from '../components/panels/DecisionsCard';
import { InboxCard } from '../components/panels/InboxCard';
import { TaskBoard } from '../components/panels/TaskBoard';
import { SchedulesCard } from '../components/panels/SchedulesCard';

export function CommandPage() {
  return (
    <div className="flex flex-col gap-6 panel-fade-in">
      <SystemHealthStrip />
      <KpiRow />
      <AttentionBar />
      <EmergencyStopBanner />

      <CollapsibleSection id="live" title="Live" defaultOpen>
        <LiveSessionsCard />
      </CollapsibleSection>

      <CollapsibleSection id="tokens" title="Tokens" defaultOpen>
        <TokenUsageCard />
      </CollapsibleSection>

      <CollapsibleSection id="observability" title="Observability" defaultOpen>
        <PairedGrid>
          <CacheEfficiencyCard />
          <SessionOutcomesCard />
        </PairedGrid>
        <PairedGrid>
          <ToolLatencyCard />
          <HookActivityCard />
        </PairedGrid>
        <PairedGrid>
          <ProjectBreakdownCard />
          <AgentFanoutCard />
        </PairedGrid>
        <PairedGrid>
          <EditAcceptanceCard />
          <ProductivityCard />
        </PairedGrid>
        <PressurePanel />
      </CollapsibleSection>

      <CollapsibleSection id="hitl" title="HITL — Decisions & Inbox" defaultOpen>
        <PairedGrid>
          <DecisionsCard />
          <InboxCard />
        </PairedGrid>
      </CollapsibleSection>

      <CollapsibleSection id="mission-control" title="Mission Control" defaultOpen>
        <div className="space-y-6">
          <TaskBoard />
          <SchedulesCard />
        </div>
      </CollapsibleSection>
    </div>
  );
}

function PairedGrid({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4 auto-rows-fr [&>*]:h-full">
      {children}
    </div>
  );
}
