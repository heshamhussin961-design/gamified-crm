import { Stack, useLocalSearchParams } from 'expo-router';
import ChatThreadScreen from '../../components/ChatThreadScreen';

export default function ChatThread() {
  const { id, name } = useLocalSearchParams();
  return (
    <>
      <Stack.Screen options={{ title: name || '' }} />
      <ChatThreadScreen otherId={id} otherName={name} />
    </>
  );
}
