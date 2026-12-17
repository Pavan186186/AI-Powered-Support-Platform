import apiClient from "./client";

export async function listTickets(filters = {}) {
  const response = await apiClient.get("/tickets", { params: filters });
  return response.data.tickets;
}

export async function createTicket(payload) {
  const response = await apiClient.post("/tickets", payload);
  return response.data;
}

export async function getTicket(ticketId) {
  const response = await apiClient.get(`/tickets/${ticketId}`);
  return response.data;
}

export async function listTicketLogs(ticketId, filters = {}) {
  const response = await apiClient.get(`/tickets/${ticketId}/logs`, { params: filters });
  return response.data.logs;
}

export async function addTicketLogs(ticketId, logs) {
  const response = await apiClient.post(`/tickets/${ticketId}/logs`, { logs });
  return response.data.logs;
}

export async function getLatestInvestigation(ticketId) {
  const response = await apiClient.get(`/tickets/${ticketId}/investigations/latest`);
  return response.data;
}

export async function runInvestigation(ticketId) {
  const response = await apiClient.post(`/tickets/${ticketId}/investigations`);
  return response.data;
}
