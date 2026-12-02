import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { TemplatesClient } from "@/components/TemplatesClient";
import { studioApi } from "@/lib/api";

describe("TemplatesClient", () => {
  it("displays Blender readiness status and 3D templates", async () => {
    vi.spyOn(studioApi, "list3DTemplates").mockResolvedValueOnce({
      blender_installed: false,
      blender_executable: null,
      templates: [
        {
          template_id: "black_hole",
          name: "Black Hole & Accretion Disk",
          category: "Space & Astrophysics",
          description: "Relativistic accretion disk template.",
          supported_aspect_ratios: ["16:9", "9:16"],
          default_parameters: { camera_distance: 11.0, camera_movement: "Orbit" },
        },
      ],
    });

    render(<TemplatesClient />);

    expect(
      await screen.findByText(/Blender Not Installed Yet/i)
    ).toBeInTheDocument();
    expect(screen.getByText("Black Hole & Accretion Disk")).toBeInTheDocument();
  });
});
