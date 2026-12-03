export type PanelName = 'materials' | 'hpedia' | 'writing-reference' | 'bulletin' | 'retriever' | 'schedules' | 'chat' | 'feishu' | 'test-cleanup';

export function PanelIcon({name}: {name: PanelName | 'settings'}) {
  return <span className="panel-icon" aria-hidden="true" style={{maskImage: `url("./icons/${name}.svg")`}}/>;
}
