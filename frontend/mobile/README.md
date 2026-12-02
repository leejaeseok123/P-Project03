# Welcome to your Expo app 👋

## Backend integration

Copy `.env.example` to `.env.local` for a new setup. The local file is ignored by Git.
`EXPO_PUBLIC_API_URL` points to the backend (port 8000), not the AI server or its SSH tunnel (port 8001).
Set `EXPO_PUBLIC_USE_MOCK=true` to use the existing frontend demo data, or `false` for actual API requests.
Expo public variables are included in the app bundle; only use public configuration values here.

For a local web smoke test, run `npm ci`, then `npx expo start --web --localhost --port 8081`.
The backend must allow the web origin via `CORS_ORIGINS=["http://localhost:8081","http://127.0.0.1:8081"]`.
Reload the app after changing `.env.local` values.
This checks the web UI and backend integration; Android runtime testing still requires a physical device or emulator.
Voice analysis currently supports file upload only; the actual voice AI API has not been connected.

Checks: `npx expo lint` and `npx tsc --noEmit`.

This is an [Expo](https://expo.dev) project created with [`create-expo-app`](https://www.npmjs.com/package/create-expo-app).

## Get started

1. Install dependencies

   ```bash
   npm install
   ```

2. Start the app

   ```bash
   npx expo start
   ```

In the output, you'll find options to open the app in a

- [development build](https://docs.expo.dev/develop/development-builds/introduction/)
- [Android emulator](https://docs.expo.dev/workflow/android-studio-emulator/)
- [iOS simulator](https://docs.expo.dev/workflow/ios-simulator/)
- [Expo Go](https://expo.dev/go), a limited sandbox for trying out app development with Expo

You can start developing by editing the files inside the **src/app** directory. This project uses [file-based routing](https://docs.expo.dev/router/introduction).

## Get a fresh project

When you're ready, run:

```bash
npm run reset-project
```

This command will move the starter code to the **example** directory and create a blank **src/app** directory where you can start developing.

### Other setup steps

- To set up ESLint for linting, run `npx expo lint`, or follow our guide on ["Using ESLint and Prettier"](https://docs.expo.dev/guides/using-eslint/)
- If you'd like to set up unit testing, follow our guide on ["Unit Testing with Jest"](https://docs.expo.dev/develop/unit-testing/)
- Learn more about the TypeScript setup in this template in our guide on ["Using TypeScript"](https://docs.expo.dev/guides/typescript/)

## Learn more

To learn more about developing your project with Expo, look at the following resources:

- [Expo documentation](https://docs.expo.dev/): Learn fundamentals, or go into advanced topics with our [guides](https://docs.expo.dev/guides).
- [Learn Expo tutorial](https://docs.expo.dev/tutorial/introduction/): Follow a step-by-step tutorial where you'll create a project that runs on Android, iOS, and the web.

## Join the community

Join our community of developers creating universal apps.

- [Expo on GitHub](https://github.com/expo/expo): View our open source platform and contribute.
- [Discord community](https://chat.expo.dev): Chat with Expo users and ask questions.
