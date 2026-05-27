import { CollapsibleSection } from '../components/ui/CollapsibleSection';
import { MCPPanel } from '../components/panels/MCPPanel';
import { SkillCostCard } from '../components/panels/SkillCostCard';
import { ContextHealthCard } from '../components/panels/ContextHealthCard';
import { SolverStatusCard } from '../components/panels/SolverStatusCard';
import { SkillsRegistry } from '../components/panels/SkillsRegistry';

export function SkillsPage() {
  return (
    <div className="flex flex-col gap-6 panel-fade-in">
      <CollapsibleSection id="skills.mcp" title="MCP servers" defaultOpen>
        <MCPPanel />
      </CollapsibleSection>
      <CollapsibleSection id="skills.cost" title="Skill economics" defaultOpen>
        <SkillCostCard />
      </CollapsibleSection>
      <CollapsibleSection id="skills.registry" title="Context health + registry" defaultOpen>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 auto-rows-fr [&>*]:h-full">
          <ContextHealthCard />
          <SolverStatusCard />
          <div className="lg:col-span-1">
            <SkillsRegistry />
          </div>
        </div>
      </CollapsibleSection>
    </div>
  );
}
