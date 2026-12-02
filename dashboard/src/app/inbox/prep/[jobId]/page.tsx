import { redirect } from "next/navigation";

export default async function OldPrep({ params }: { params: Promise<{ jobId: string }> }) {
  const { jobId } = await params;
  redirect(`/interview/${jobId}`);
}
