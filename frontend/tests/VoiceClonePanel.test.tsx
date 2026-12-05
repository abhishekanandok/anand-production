import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VoiceClonePanel } from "@/components/VoiceClonePanel";
import { studioApi } from "@/lib/api";
import type { VoiceCloneCatalog } from "@/types/studio";

const base: VoiceCloneCatalog = {
  configured: true,
  detail: "Ready",
  languages: ["en-IN", "en-US", "hi-IN"],
  consent_scripts: { "hi-IN": "मैं इस आवाज का मालिक हूं और मैं सहमति देता हूं" },
  price_per_million_chars_usd: 60,
  voices: [],
};

afterEach(() => vi.restoreAllMocks());

describe("VoiceClonePanel", () => {
  it("explains what is missing when cloning is not configured", async () => {
    vi.spyOn(studioApi, "listVoiceClones").mockResolvedValue({
      ...base,
      configured: false,
      detail: "Set GOOGLE_CLOUD_PROJECT and Google Cloud credentials.",
    });
    render(<VoiceClonePanel />);
    expect(await screen.findByText(/Voice cloning is not set up yet/)).toBeInTheDocument();
    expect(screen.getByText(/GOOGLE_CLOUD_PROJECT/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Create cloned voice/ })).toBeDisabled();
  });

  it("shows Google's exact consent sentence and previews an existing clone", async () => {
    vi.spyOn(studioApi, "listVoiceClones").mockResolvedValue({
      ...base,
      voices: [{ id: "v1", name: "Anand narrator", language_code: "hi-IN", reference_seconds: 9.8, created_at: "" }],
    });
    const preview = vi
      .spyOn(studioApi, "previewVoiceClone")
      .mockResolvedValue({ mime_type: "audio/wav", duration_seconds: 1.2, audio_base64: "UklGRg==" });
    render(<VoiceClonePanel />);
    expect(await screen.findByText("Anand narrator")).toBeInTheDocument();
    expect(screen.getByText(base.consent_scripts["hi-IN"])).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Preview/ }));
    await waitFor(() => expect(preview).toHaveBeenCalledWith("v1", expect.any(String)));
    // Creating needs a name, both recordings and the owner's confirmation.
    expect(screen.getByRole("button", { name: /Create cloned voice/ })).toBeDisabled();
  });
});
