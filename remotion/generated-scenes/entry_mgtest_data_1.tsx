import React from "react";
import { Composition, registerRoot } from "remotion";
import { GeneratedScene } from "./scene_mgtest_data_1";

const Root: React.FC = () => (
  <Composition
    id="GeneratedScene"
    component={GeneratedScene}
    durationInFrames={168}
    fps={30}
    width={1920}
    height={1080}
  />
);

registerRoot(Root);
