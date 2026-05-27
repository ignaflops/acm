import { CollapsibleSection } from '../components/ui/CollapsibleSection';
import { HeatmapGrid } from '../components/panels/HeatmapGrid';
import { ChartsStrip } from '../components/panels/ChartsStrip';
import { OtelPanel } from '../components/panels/OtelPanel';
import { TopSkills } from '../components/panels/TopSkills';
import { UnifiedFailures } from '../components/panels/UnifiedFailures';
import { SessionsTable } from '../components/panels/SessionsTable';

export function ActivityPage() {
  return (
    <div className="flex flex-col gap-6 panel-fade-in">
      <CollapsibleSection id="activity.patterns" title="Patterns" defaultOpen>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 auto-rows-fr [&>*]:h-full">
          <HeatmapGrid />
          <ChartsStrip />
        </div>
      </CollapsibleSection>
      <CollapsibleSection id="activity.firehose" title="Telemetry firehose" defaultOpen>
        <OtelPanel />
      </CollapsibleSection>
      <CollapsibleSection id="activity.skills-failures" title="Top skills + failures" defaultOpen>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 auto-rows-fr [&>*]:h-full">
          <TopSkills />
          <UnifiedFailures />
        </div>
      </CollapsibleSection>
      <CollapsibleSection id="activity.sessions" title="All sessions" defaultOpen>
        <SessionsTable />
      </CollapsibleSection>
    </div>
  );
}
