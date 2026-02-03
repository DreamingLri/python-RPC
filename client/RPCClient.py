import socket
from socket import *
import json
import argparse
import ipaddress
import threading

def parse_args():
    parser = argparse.ArgumentParser(description='RPC Client Starter')
    parser.add_argument(
        '-i', '--reg_ip',
        type=str,
        help='Registrar Server IP',
        required= True,
        default='127.0.0.1'
        )
    
    parser.add_argument(
        '-p', '--reg_port',
        type=int,
        help='Registrar Server Port',
        required= True,
        default= 8080
        )
    
    return parser.parse_args()

def recv_all(sock):
    # Read length
    length_bytes = b''
    while len(length_bytes) < 4:
        try:
            chunk = sock.recv(4 - len(length_bytes))
            if not chunk:
                return None
            length_bytes += chunk
        except timeout:
            return None
        except Exception:
            return None

    length = int.from_bytes(length_bytes, byteorder='big')

    # Read body
    data = b''
    while len(data) < length:
        try:
            chunk = sock.recv(length - len(data))
            if not chunk:
                return None
            data += chunk
        except timeout:
            return None
        except Exception:
            return None

    return length_bytes + data

# 解决粘包问题
#消息序列化
def format_message(data):
    data = json.dumps(data).encode()
    return len(data).to_bytes(4, byteorder='big') + data

#消息反序列化
def parse_message(data):
    if not data:
        return None
    message_length = int.from_bytes(data[:4], byteorder='big')
    if len(data) < 4 + message_length:
        return None
    return json.loads(data[4:4 + message_length].decode())

class RPCClient:
    def __init__(self, ip, port):
        self.reg_ip = ip
        self.reg_port = port
        self.ip = None
        self.port = None

    def call(self, function, *args):
        ClientSocket = None
        try:
            if self.ip == None or self.port == None:
                print('You are not connect to any server, please use func join_server() first!')
                return
            
            if ipaddress.ip_address(self.ip).version == 6:
                ip_address = ipaddress.IPv6Address(self.ip).compressed
                ClientSocket = socket(AF_INET6, SOCK_STREAM)
                ClientSocket.connect((ip_address, self.port))
            else:
                ClientSocket = socket(AF_INET, SOCK_STREAM)
                ClientSocket.connect((self.ip, self.port))


            ClientSocket.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
            ClientSocket.settimeout(5)
            print("Connected to server at {}:{}".format(self.ip, self.port))
            data = {
                'function': function,
                'args': args
            }        
        except ConnectionError as e:
            print('Cannot connect to server {}:{}'.format(self.ip, self.port))
            if ClientSocket:
                ClientSocket.close()
            return
        except timeout as e:
            print("Connection timeout")
            if ClientSocket:
                ClientSocket.close()
            return
        except Exception as e:
            print(f"Error connecting: {e}")
            if ClientSocket:
                ClientSocket.close()
            return

        try:
            ClientSocket.sendall(format_message(data))
        except Exception as e:
            print('Send message error {}'.format(str(e)))
            ClientSocket.close()
            return

        try:
            result = recv_all(ClientSocket)
            result = parse_message(result)

            if result is None:
                print('Cannot parse message from server')
            elif result.get('result') == 'Function not found':
                print('Function {} not found'.format(function))
            else:    
                print('function: {}, args: {}, result: {}'.format(function, args, result['result']))

        except timeout as e:
            print("Connection timeout")
        except ConnectionError as e:
            print("Cannot connect to server {}:{}".format(self.ip, self.port))
        except Exception as e:
            print("Error: {}".format(str(e)))
        finally:
             ClientSocket.close()
        
    
    def list_functions(self):
        ClientSocket = None
        try:
            if ipaddress.ip_address(self.reg_ip).version == 6:
                ip_address = ipaddress.IPv6Address(self.reg_ip).compressed
                ClientSocket = socket(AF_INET6, SOCK_STREAM)
                ClientSocket.connect((ip_address, self.reg_port))
            else:
                ClientSocket = socket(AF_INET, SOCK_STREAM)
                ClientSocket.connect((self.reg_ip, self.reg_port))

            data = {
                'function': 'list'
            }

            ClientSocket.settimeout(5)
            ClientSocket.send(format_message(data))

            result = recv_all(ClientSocket)
            result = parse_message(result)
            print('Available functions: {}'.format(result))
            ClientSocket.close()
            return result
        except Exception as e:
            print('Error list_functions: {}'.format(str(e)))
            if ClientSocket:
                ClientSocket.close()

    def list_online_servers(self):
        ClientSocket = None
        try:
            if ipaddress.ip_address(self.reg_ip).version == 6:
                ip_address = ipaddress.IPv6Address(self.reg_ip).compressed
                ClientSocket = socket(AF_INET6, SOCK_STREAM)
                ClientSocket.connect((ip_address, self.reg_port))
            else:
                ClientSocket = socket(AF_INET, SOCK_STREAM)
                ClientSocket.connect((self.reg_ip, self.reg_port))

            data = {
                'function': 'list_online_servers'
            }
            ClientSocket.settimeout(5)
            ClientSocket.send(format_message(data))
            result = recv_all(ClientSocket)
            result = parse_message(result)
            print('Online servers: {}'.format(result))
            ClientSocket.close()
        except Exception as e:
             print('Error list_online_servers: {}'.format(str(e)))
             if ClientSocket:
                 ClientSocket.close()

    def join_server(self):
        ClientSocket = None
        try:
            if ipaddress.ip_address(self.reg_ip).version == 6:
                ip_address = ipaddress.IPv6Address(self.reg_ip).compressed
                ClientSocket = socket(AF_INET6, SOCK_STREAM)
                ClientSocket.connect((ip_address, self.reg_port))
            else:
                ClientSocket = socket(AF_INET, SOCK_STREAM)
                ClientSocket.connect((self.reg_ip, self.reg_port))

            data = {
                'function': 'join_server'
            }
            ClientSocket.settimeout(5)
            ClientSocket.send(format_message(data))

            result = recv_all(ClientSocket)
            result = parse_message(result)

            if result == 'No server to connect':
                print('There are no servers to connect!')
                ClientSocket.close()
                return
            
            if result:
                self.ip = result[1]
                self.port = result[2]
            else:
                print('Failed to join server (invalid response)')
            ClientSocket.close()

        except Exception as e:
            print('Error join_server: {}'.format(str(e)))
            if ClientSocket:
                ClientSocket.close()



    
if __name__ == "__main__":
    args = parse_args()
    reg_ip = args.reg_ip
    reg_port = args.reg_port
    # client = RPCClient(reg_ip, reg_port)
    # client.list_functions()
    # client.list_online_servers()
    # client.join_server()
    # client.call('add', 1, 2)
    # client.call('sub', 3, 2)
    # client.call('mul', 3, 2)

    threads = []
    for i in range(10):
        client = RPCClient(reg_ip, reg_port)
        client.join_server()
        t = threading.Thread(target=client.call, args=('add', 1, 2))
        threads.append(t)
        t.start()

    for t in threads:
        t.join()
        
    






