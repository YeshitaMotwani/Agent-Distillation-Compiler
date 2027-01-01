import DemoPage from "@/components/demo/page";

export const metadata = {
  title: "Live Demo | Agent Distillation Compiler",
  description: "Try hybrid student/teacher code generation with real-time complexity routing.",
};

export default function DemoRoute() {
  return (
    <main>
      <DemoPage />
    </main>
  );
}