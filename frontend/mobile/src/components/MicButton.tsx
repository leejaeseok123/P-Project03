import { View, Image, Pressable, Animated, StyleSheet } from "react-native";

// 피그마 빛(Ellipse 2~17)과 원판(Ellipse 18)을 흐림 효과까지 그대로 그린 이미지
// 이미지 크기: 440 x 432 (가운데에 원판 264 x 255)
const BOX_W = 440;
const BOX_H = 432;
const PLATE_W = 264;
const PLATE_H = 255;
// 마이크: 피그마 Union-2 (바깥 그림자 + 안쪽 그림자 포함) 85 x 132
const MIC_W = 85;
const MIC_H = 132;

type Props = {
  pulse: Animated.Value;
  onPress: () => void;
  scale?: number; // 화면이 작으면 1보다 작게 (전체를 같은 비율로 줄임)
};

export default function MicButton({ pulse, onPress, scale = 1 }: Props) {
  return (
    // 바깥 칸은 줄어든 크기만큼만 자리를 차지하고, 안쪽 그림은 가운데를 기준으로 축소
    // pointerEvents="box-none": 큰 빛 그림이 주변 버튼(뒤로가기 등) 터치를 막지 않게
    <View
      pointerEvents="box-none"
      style={{ width: BOX_W * scale, height: BOX_H * scale }}
    >
      <View
        pointerEvents="box-none"
        style={[
          styles.box,
          {
            position: "absolute",
            left: (BOX_W * scale - BOX_W) / 2,
            top: (BOX_H * scale - BOX_H) / 2,
            transform: [{ scale }],
          },
        ]}
      >
        {/* 주변 빛: 녹음 중에 숨 쉬듯 커졌다 작아짐 */}
        <Animated.Image
          pointerEvents="none"
          source={require("../../assets/images/glow.png")}
          style={[styles.layer, { transform: [{ scale: pulse }] }]}
        />
        {/* 흰 원판 */}
        <Image
          pointerEvents="none"
          source={require("../../assets/images/plate.png")}
          style={styles.layer}
        />
        {/* 마이크 (원판만 눌리게) */}
        <Pressable style={styles.plate} onPress={onPress}>
          <Image
            pointerEvents="none"
            source={require("../../assets/images/mic.png")}
            style={styles.mic}
          />
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  box: {
    width: BOX_W,
    height: BOX_H,
    alignItems: "center",
    justifyContent: "center",
  },
  layer: { position: "absolute", left: 0, top: 0, width: BOX_W, height: BOX_H },
  plate: {
    width: PLATE_W,
    height: PLATE_H,
    borderRadius: PLATE_W / 2,
    alignItems: "center",
    justifyContent: "center",
  },
  mic: { width: MIC_W, height: MIC_H, marginTop: 4 },
});
