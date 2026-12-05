import React from "react";
import { Composition, registerRoot } from "remotion";
import { GeneratedScene } from "./scene_mgtest_kt_1";

const Root: React.FC = () => (
  <Composition
    id="GeneratedScene"
    component={GeneratedScene}
    durationInFrames={138}
    fps={30}
    width={1080}
    height={1920}
  />
);

registerRoot(Root);
