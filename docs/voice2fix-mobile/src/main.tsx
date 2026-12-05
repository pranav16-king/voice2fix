import { AppRegistry } from 'react-native';
import App from '../App';

AppRegistry.registerComponent('Voice2FixMobile', () => App);

const rootTag = document.getElementById('root');
if (rootTag) {
  AppRegistry.runApplication('Voice2FixMobile', { rootTag });
}
