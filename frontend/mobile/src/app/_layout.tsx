import { Stack } from "expo-router";

export default function RootLayout() {
  return (
    <Stack
      screenOptions={{
        headerTitleAlign: "center",
        headerTransparent: false,
        headerStyle: { backgroundColor: "#F5F7FA" },
        headerShadowVisible: false,
      }}
    >
      <Stack.Screen name="index" options={{ headerShown: false }} />{" "}
      <Stack.Screen name="sms" options={{ title: "문자 분석" }} />
      <Stack.Screen name="url" options={{ title: "URL 분석" }} />
      <Stack.Screen name="voice" options={{ title: "통화 녹음 분석" }} />
      <Stack.Screen name="result/[id]" options={{ title: "분석 결과" }} />
      <Stack.Screen name="live" options={{ headerShown: false }} />
    </Stack>
  );
}
