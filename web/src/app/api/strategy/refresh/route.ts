import { NextResponse } from "next/server";
import { dispatchWorkflowFile } from "@/lib/github";

export async function POST() {
  try {
    const result = await dispatchWorkflowFile("youtube-strategist.yml", "main");
    if (!result.ok) {
      return NextResponse.json(
        {
          ok: false,
          message: result.message || "Failed to dispatch youtube-strategist workflow",
        },
        { status: result.status || 500 }
      );
    }

    return NextResponse.json({
      ok: true,
      message: "YouTube Studio sync & trend strategist workflow dispatched.",
    });
  } catch (err) {
    return NextResponse.json(
      {
        ok: false,
        message: err instanceof Error ? err.message : "Failed to trigger strategy refresh",
      },
      { status: 500 }
    );
  }
}
