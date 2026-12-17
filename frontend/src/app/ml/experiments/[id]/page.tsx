import { ExperimentWorkspace } from "@/components/ml/experiment/experiment-workspace";

export default async function MlExperimentPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <ExperimentWorkspace experimentId={decodeURIComponent(id)} />;
}
